#!/bin/bash
# Read box images with each VLM in turn, on one GPU. --time is the hard cap on GPU use.
#   sbatch --export=ALL,VENV=<vllm venv>,IMAGES=<dir>/images,OUT=<dir>/reads damage/longleaf.sbatch [model ...]
# NewsBench pages (page_boxes.py): add MAX_LEN=16384,MAX_TOKENS=4096,WORKERS=16,PER_MODEL=25m to --export.
# More passes per model: export RUNS='--tag @p --logprobs;--tag @big --transform big' before sbatch.
# Fetch the weights first on a CPU node (hf download <id>), so the GPU never waits on a download.
#SBATCH --job-name=damage-ocr
#SBATCH --partition=l40-gpu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=2:00:00
#SBATCH --output=damage-ocr-%j.log
cd "$SLURM_SUBMIT_DIR"; source "$VENV/bin/activate"; export HF_HUB_OFFLINE=1
MODELS=("$@")
[ $# -eq 0 ] && MODELS=(glm-ocr paddleocr-vl mineru surya lightonocr dots-mocr chandra olmocr qwen-plain qwen-illegible)
PORT=$((20000 + SLURM_JOB_ID % 20000)); up=""; PID=""
stop() { [ -n "$PID" ] && kill "$PID" 2>/dev/null && wait "$PID" 2>/dev/null; PID=""; up=""; }
trap stop EXIT
for m in "${MODELS[@]}"; do
  hf=$(python -c "import json,sys;print(json.load(open('damage/models.json'))[sys.argv[1]]['hf'])" "$m")
  flags=$(python -c "import json,sys;print(json.load(open('damage/models.json'))[sys.argv[1]].get('serve',''))" "$m")
  if [ "$hf" != "$up" ]; then
    stop
    # shellcheck disable=SC2086
    vllm serve "$hf" --port $PORT --max-model-len "${MAX_LEN:-8192}" --max-num-seqs "${WORKERS:-8}" --gpu-memory-utilization .85 $flags > "vllm-$m-$SLURM_JOB_ID.log" 2>&1 &
    PID=$!
    for _ in $(seq 120); do                       # 10 minutes to load, or give up on this model
      curl -sf localhost:$PORT/health > /dev/null && up=$hf && break
      kill -0 $PID 2>/dev/null || break
      sleep 5
    done
    [ "$up" = "$hf" ] || { echo "$m: server did not start"; stop; continue; }
  fi
  IFS=';' read -ra runs <<< "${RUNS:- }"         # one pass over the images per entry
  for run in "${runs[@]}"; do
    # shellcheck disable=SC2086
    timeout "${PER_MODEL:-15m}" python damage/run_boxes.py "$m" --images "$IMAGES" --out "$OUT" --url http://localhost:$PORT/v1 \
      --max-tokens "${MAX_TOKENS:-2048}" --workers "${WORKERS:-8}" $run
  done
done
sacct -j "$SLURM_JOB_ID" --format=JobID,Elapsed,State -X
