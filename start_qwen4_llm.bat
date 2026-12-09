@echo off
title Comics AI - Qwen4-35B-A3B Local LLM Server
echo Starting llama-server with Qwen4-35B-A3B-UD-IQ2_XXS (Engram offloaded to SSD/CPU)...
"C:\Users\hshbu\llama-cpp\llama-server.exe" ^
  -m "C:\Users\hshbu\models\Qwen4-35B-A3B-UD-IQ2_XXS-00001-of-00002.gguf" ^
  --alias "Qwen4-35B-A3B-UD-IQ2_XXS" ^
  --load-mode mmap ^
  --lazy-mode on ^
  -ot "per_layer_token_embd=CPU" ^
  -ngl 99 ^
  -c 8192 ^
  --min-p 0.01 ^
  --presence-penalty 1.5 ^
  --reasoning-budget 0 ^
  --host 127.0.0.1 ^
  --port 11434
pause
