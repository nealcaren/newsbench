#!/bin/bash
# One GPU job: newspaper-ocr 0.16.0 with GLM-OCR in four set-ups, then Chandra OCR 2 on AS's boxes.
# Chandra on whole pages came from an earlier run (slurm/clean_chandra_wholepage.py). This job used 35.5 GPU minutes.
# --time is the hard cap on GPU use. Layout is done beforehand on a CPU; weights must be in HF_HOME already.
#   sbatch --export=ALL,W=<work dir>,GLM_VENV=...,NPO_VENV=...,CHANDRA_VLLM=...,CHANDRA_VENV=...,NPO_REPO=<0.16.0 checkout>,Y8M=<onnx> \
#       slurm/release_vs_chandra.sbatch
# GLM_VENV and CHANDRA_VLLM have vllm; NPO_VENV has newspaper-ocr[run]==0.16.0 and doclayout; CHANDRA_VENV has chandra-ocr==0.3.0.
#SBATCH --job-name=nb-chandra-short
#SBATCH --partition=l40-gpu
#SBATCH --qos=gpu_access
#SBATCH --gres=gpu:nvidia_l40s:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=0:35:00
#SBATCH --output=nb-chandra-%j.log
# Submit from the newsbench checkout.
cd "$SLURM_SUBMIT_DIR" && [ -f score.py ] || { echo "submit from the newsbench checkout"; exit 1; }
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
export HF_HUB_OFFLINE=1 VLLM_USE_FLASHINFER_SAMPLER=0
PORT=$((20000 + SLURM_JOB_ID % 20000)); PID=
stop() { [ -n "$PID" ] && kill "$PID" 2>/dev/null && wait "$PID" 2>/dev/null; PID=; }
trap stop EXIT
serve() {   # serve <log name> <vllm> <args...>: 8 minutes to come up, or give up
  local log=$1 bin=$2; shift 2
  PATH="$(dirname "$bin"):$PATH" "$bin" serve "$@" --port $PORT > "$W/vllm-$log-$SLURM_JOB_ID.log" 2>&1 & PID=$!
  for _ in $(seq 96); do
    curl -sf localhost:$PORT/health > /dev/null && { echo "$log up at ${SECONDS}s"; return 0; }
    kill -0 $PID 2>/dev/null || break
    sleep 5
  done
  echo "$log: server did not start"; tail -20 "$W/vllm-$log-$SLURM_JOB_ID.log"; stop; return 1
}
step() { echo "== $1 at ${SECONDS}s"; shift; "$@" || echo "FAILED: $* ($?)"; }

if serve glm "$GLM_VENV/bin/vllm" zai-org/GLM-OCR --served-model-name glm-ocr --max-model-len 16384 --max-num-seqs 256 \
    --speculative-config '{"method": "mtp", "num_speculative_tokens": 2}' --gpu-memory-utilization 0.65 \
    --limit-mm-per-prompt '{"image": 1}'; then
  N=("$NPO_VENV/bin/newspaper-ocr" run --server "http://localhost:$PORT/v1")
  step doclayout timeout 8m "$NPO_VENV/bin/python" "$NPO_REPO/benchmarks/regression/bench.py" run doclayout-glm-vllm \
    --label 0.16.0 --newsbench "$PWD" --out "$W/doclayout-glm" --no-cache --server "http://localhost:$PORT/v1" --served-name glm-ocr
  step as-plain timeout 6m "${N[@]}" --from-crops "$W/as-plain.parquet" --outdir "$W/as-plain"
  step as-best timeout 6m "${N[@]}" --from-crops "$W/as-best.parquet" --outdir "$W/as-best" --join-boxes --read-mastheads
  step y8m-best timeout 6m "${N[@]}" --from-crops "$W/y8m-best.parquet" --outdir "$W/y8m-best" \
    --layout-model "$Y8M" --weak-boxes --join-boxes --read-mastheads
  stop
fi
if serve chandra "$CHANDRA_VLLM/bin/vllm" datalab-to/chandra-ocr-2 --served-model-name chandra --dtype bfloat16 \
    --max-model-len 40960 --max-num-seqs 48 --gpu-memory-utilization 0.85 --enable-prefix-caching \
    --mm-processor-kwargs '{"min_pixels": 3136, "max_pixels": 6291456}'; then
  C=("$CHANDRA_VENV/bin/python" chandra_bench.py); U=(--url "http://localhost:$PORT")
  step boxes timeout 25m "${C[@]}" boxes "$W/as-plain.parquet" --out "$W/chandra-as" "${U[@]}" --workers 32
fi
echo "done at ${SECONDS}s"
