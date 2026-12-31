#!/usr/bin/env python3
"""Train Qwen3 0.6B to pick Omi's action, on exactly the prompt Omi sends it.

Usage: train.py <base model> <train.jsonl> <out folder> [passes]
"""
import json, math, random, sys, time
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from answers import written

base, path, out, passes = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]) if len(sys.argv) > 4 else 2
random.seed(1), torch.manual_seed(1)
tokenizer = AutoTokenizer.from_pretrained(base)
rows = [json.loads(line) for line in open(path)]
exam = {json.loads(line)["text"].lower().strip(" .?!") for line in open("data/exam.jsonl")}
rows = [row for row in rows if row["text"].lower().strip(" .?!") not in exam]

DONE = {"open_app": "Opening it.", "switch_workspace": "Switched workspace.", "adjust_audio": "Turned volume up.", "adjust_display": "Turned brightness down.",
        "media_control": "Paused.", "window_action": "Closed the window.", "desktop_action": "Done.", "set_theme": "Switching theme.", "open_panel": "Opening the panel."}
ANSWERS = ["It's a little more complicated than that, but in short, yes.", "I found two of them and fixed the first.", "That was in 1969.", "Sure, here's a short one for you."]

def talk_before(row):
  """An earlier exchange that has nothing to do with it, so that what came before doesn't decide."""
  if "before" in row:
    return row["before"]
  if random.random() > 0.35:
    return []
  said = []
  for other in random.sample(rows, random.choice([1, 1, 2])):
    said += [{"role": "user", "content": other["text"][:220]}, {"role": "assistant", "content": DONE.get(other["tool"], random.choice(ANSWERS))}]
  return said

names = json.load(open("data/names.json"))
COPIED = {"open_app": ("name", "app"), "open_url": ("url", "url"), "web_search": ("query", "query"), "set_theme": ("theme", "theme"),
          "dictate_text": ("text", "text"), "desktop_action": ("label", "label")}

def renamed(row):
  """The same phrase about another app, search or text, with the answer spelled the way the phrase has it."""
  key, kind = COPIED.get(row["tool"], ("", ""))
  value = row["args"].get(key)
  at = row["text"].lower().find(value.lower()) if value else -1
  if at < 0:
    return row
  said = row["text"][at:at + len(value)]
  if random.random() < 0.75:
    said = random.choice(names[kind])
    if row["text"] == row["text"].lower():
      said = said.lower()
  return row | {"text": row["text"][:at] + said + row["text"][at + len(value):], "args": row["args"] | {key: said}}

def example(row):
  row = renamed(row)
  messages = [*talk_before(row), {"role": "user", "content": row["text"]}]
  prompt = tokenizer.apply_chat_template(messages, add_generation_prompt=True, enable_thinking=False, tokenize=False)
  answer = written(row["tool"], row["args"]) + "<|im_end|>"
  asked, answered = (tokenizer(text, add_special_tokens=False)["input_ids"] for text in (prompt, answer))
  return asked + answered, len(asked)

def batches(size):
  order = random.sample(rows, len(rows))
  for start in range(0, len(order) - size + 1, size):
    yield [example(row) for row in order[start:start + size]]

SIZE, RATE = 32, 3e-5
model = AutoModelForCausalLM.from_pretrained(base, dtype=torch.bfloat16, attn_implementation="sdpa").cuda()
model.train()
master = [parameter.detach().float().clone().requires_grad_() for parameter in model.parameters()]
optimizer = torch.optim.AdamW(master, lr=RATE, weight_decay=0.01, fused=True)
steps = int(len(rows) // SIZE * passes)
print(len(rows), "phrases,", steps, "steps", flush=True)
step, started, total = 0, time.time(), 0.0
while step < steps:
  for batch in batches(SIZE):
    longest = max(len(ids) for ids, _ in batch)
    ids = torch.full((SIZE, longest), tokenizer.pad_token_id)
    mask, labels = torch.zeros_like(ids), torch.full_like(ids, -100)
    for number, (tokens, asked) in enumerate(batch):
      ids[number, :len(tokens)] = torch.tensor(tokens)
      mask[number, :len(tokens)] = 1
      labels[number, asked:len(tokens)] = ids[number, asked:len(tokens)]
    hidden = model.model(input_ids=ids.cuda(), attention_mask=mask.cuda(), use_cache=False).last_hidden_state[:, :-1]
    wanted = labels[:, 1:].cuda()
    loss = torch.nn.functional.cross_entropy(model.lm_head(hidden[wanted != -100]).float(), wanted[wanted != -100])
    loss.backward()
    for parameter, exact in zip(model.parameters(), master):
      exact.grad, parameter.grad = parameter.grad.float(), None
    torch.nn.utils.clip_grad_norm_(master, 1.0)
    rate = RATE * min(1, (step + 1) / 50) * (0.05 + 0.95 * 0.5 * (1 + math.cos(math.pi * step / steps)))
    for group in optimizer.param_groups:
      group["lr"] = rate
    optimizer.step()
    optimizer.zero_grad()
    with torch.no_grad():
      for parameter, exact in zip(model.parameters(), master):
        parameter.copy_(exact)
    total, step = total + loss.item(), step + 1
    if step % 25 == 0:
      print(f"{step}/{steps} loss {total / 25:.4f} {time.time() - started:.0f}s", flush=True)
      total = 0.0
    if step >= steps:
      break
model.save_pretrained(out)
tokenizer.save_pretrained(out)
print("SAVED", out)
