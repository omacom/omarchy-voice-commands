#!/usr/bin/env python3
"""Ask a running model everything in a file through Omi's own code, and count what it gets right.

Usage: OMARCHY_PATH=... OMARCHY_VOICE_ROUTER_URL=http://127.0.0.1:8080/v1 score.py data/exam.jsonl [every nth] [from]
"""
import collections, json, os, statistics, sys, time
sys.path.insert(0, os.environ["OMARCHY_PATH"] + "/default/voice")
from omarchy_voice import brain

rows = [json.loads(line) for line in open(sys.argv[1])][int(sys.argv[3]) if len(sys.argv) > 3 else 0::int(sys.argv[2]) if len(sys.argv) > 2 else 1]
router = brain.RoutedVoiceBrain(os.environ["OMARCHY_VOICE_ROUTER_URL"], "omi-router", os.environ.get("MODEL_KEY", ""), type("Agent", (), {"name": "agent"}))
right = exact = unasked = blocked = commands = 0
times, missed = [], []
wrong = collections.Counter()
for row in rows:
  started = time.monotonic()
  tool, args, sure = router._route_with_confidence(row["text"], row.get("before")) or ("none", {}, 0.0)
  times.append((time.monotonic() - started) * 1000)
  acts = tool in brain._SIDE_EFFECT_TOOLS
  passes = not acts or sure >= (0.92 if brain._is_high_risk_tool(tool, args) else 0.85)
  same = lambda args: {key: str(value).lower() for key, value in args.items()} | ({"private": "yes"} if args.get("private") else {})
  is_command = row["tool"] not in ("escalate", "quick_reply", "see_screen")
  commands += is_command
  right += tool == row["tool"]
  exact += tool == row["tool"] and (tool in ("quick_reply", "see_screen") or same(args) == same(row["args"]))
  unasked += acts and passes and not is_command
  blocked += is_command and not passes
  if tool != row["tool"] or (is_command and same(args) != same(row["args"])):
    wrong[f"{row['tool']} -> {tool}"] += 1
    missed.append(f"  {row['text']!r}: wanted {row['tool']} {row['args']}, got {tool} {args} ({sure:.2f})")
count = len(rows)
print(f"{count} phrases: right action {right / count:.1%}, action and details {exact / count:.1%}, "
      f"did something nobody asked for {unasked} of {count - commands}, asked to repeat {blocked} of {commands}, median {statistics.median(times):.0f} ms")
print("\n".join(f"  {number} {pair}" for pair, number in wrong.most_common(12)))
print("\n".join(missed[:int(os.environ.get("SHOW", 40))]))
