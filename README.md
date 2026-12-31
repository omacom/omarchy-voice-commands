# Omarchy Voice Commands

The small model that lets Omi, Omarchy's voice, do quick desktop commands by itself, without an agent, an account or the internet. "Chuck this window onto workspace three" becomes `window_action|move_workspace|3` in about a tenth of a second on a desktop processor. Anything that isn't a desktop command goes to the user's agent.

It is Qwen3 0.6B, trained further on 14,624 phrases, and 397 MB at 4 bits a weight.

## What it answers

An action and its values, separated by `|`. `answers.py` lists them, and has to match `ROUTER_ACTIONS` in Omarchy's `default/voice/omarchy_voice/brain.py`. Omi sends what the person said, with up to four earlier messages and no instructions, and adds up how sure the model is of each word of its answer. Below 85%, or 92% for things like closing a window, Omi asks the person to say it again.

`escalate|local` is a question or a chat, `escalate|agent` is work for an agent.

## Files

- `data/train.jsonl`: the phrases it learns from, written by Qwen4 35B for each action and checked by it. `data/names.json` has the app names, searches and texts that are swapped into them while training, so that it learns to copy what it hears.
- `data/check.jsonl`: 3,469 phrases in other styles and with other names, never trained on.
- `data/exam.jsonl`: 182 questions written by hand. The kinds the first model got wrong were added to the training phrases, so this score flatters it.
- `generate.py` writes phrases, `build.sh` trains and packs the model, `score.py` asks a running model everything through Omi's own code.

## Scores

Version 1, 4 bits, on 1,156 phrases of `check.jsonl` that weren't looked at while it was made, and on the exam:

| | Kept-back phrases | Exam |
|---|---|---|
| Right action | 97.8% | 99.5% |
| Action and values right | 94.4% | 98.9% |
| Did something nobody asked for | 4 of 421 | 0 of 69 |
| Asked to repeat a real command | 54 of 735 | 5 of 113 |

The median answer took 86 to 95 ms on six threads of a Ryzen 9 9950X. The 8-bit version is no more accurate, and slower.

## Licence

Apache 2.0, as is [Qwen3 0.6B](https://huggingface.co/Qwen/Qwen3-0.6B), which this changes by training it further. The phrases were written with Qwen4 35B, also Apache 2.0.
