#!/usr/bin/env bash
# Starts the open-source model on this machine. Everything is official and free: llama.cpp (MIT) and Qwen3.5 4B (Apache 2.0).
set -e
mkdir -p "$HOME/llm"; cd "$HOME/llm"
if [ ! -f ok ]; then
  curl -fsSL --retry 3 -o l.tgz https://github.com/ggml-org/llama.cpp/releases/download/b13721/llama-b13721-bin-ubuntu-x64.tar.gz
  mkdir -p bin && tar xzf l.tgz -C bin && rm l.tgz
  curl -fsSL --retry 3 -o m.gguf https://huggingface.co/bartowski/Qwen_Qwen3.5-4B-GGUF/resolve/main/Qwen_Qwen3.5-4B-Q4_K_M.gguf
  touch ok
fi
S=$(find "$PWD/bin" -name llama-server -type f | head -1); export LD_LIBRARY_PATH=$(dirname "$S")
nohup "$S" -m m.gguf -c 6144 -np 1 -t 4 --host 127.0.0.1 --port 8080 --jinja --reasoning-budget 0 > server.log 2>&1 &
for i in $(seq 90); do curl -sf http://127.0.0.1:8080/health >/dev/null && echo "model ready after $((i*2))s" && exit 0; sleep 2; done
tail -30 server.log; exit 1
