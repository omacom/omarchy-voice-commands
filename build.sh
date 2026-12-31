#!/bin/bash

# Train the model and write commands.gguf, 4 bits a weight. Takes some ten minutes on an RTX 5090 with 24 GB.
# Needs uv, and llama-quantize from llama.cpp.

set -e
cd "$(dirname "$0")"

if [[ ! -d .venv ]]; then
  uv venv --python 3.12 .venv
  uv pip install --python .venv/bin/python torch transformers accelerate huggingface_hub gguf sentencepiece
fi
[[ -d base ]] || .venv/bin/hf download Qwen/Qwen3-0.6B --local-dir base
[[ -d llama.cpp ]] || git clone --depth 1 https://github.com/ggml-org/llama.cpp

.venv/bin/python train.py base data/train.jsonl out 4
.venv/bin/python llama.cpp/convert_hf_to_gguf.py out --outtype f16 --outfile full.gguf
llama-quantize full.gguf commands.gguf Q4_K_M
