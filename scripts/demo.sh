#!/bin/sh
# make demo: rebuild the data, run the three pipelines and the checks (agent off), then start the website.
# It leaves the data as it found it: data/out/in is checked to be unchanged, and data/out/trend and data/out/predict are put back.
set -e
cd "$(dirname "$0")/.."
PORT="${MEDIA_PORT:-8010}"
sum() { find "$1" -type f | sort | xargs shasum | shasum | cut -c1-12; }

echo "1/5 data: rebuild data/out/in from seed 42 and check it did not change"
before=$(sum data/out/in)
uv run python data/generate_in.py --seed 42 >/dev/null
[ "$before" = "$(sum data/out/in)" ] || { echo "data/out/in changed: the committed tables are not seed 42"; exit 1; }

echo "2/5 pipelines (agent off)"
keep=$(mktemp -d); cp -R data/out/trend data/out/predict "$keep"/
trap 'rm -rf data/out/trend data/out/predict; cp -R "$keep"/trend "$keep"/predict data/out/; rm -rf "$keep"' EXIT
make -s MODEL_PROVIDER= run-fast run-predict run-trends 2>&1 | grep -E "^Run |rror"

echo "3/5 checks"
make -s check-blocks | tail -1
make -s MODEL_PROVIDER= eval | grep -E "^Run:|PASS|FAIL" | head -20

echo "4/5 website"
if curl -s -o /dev/null "http://localhost:$PORT/docs"; then echo "  API already running on $PORT"
else nohup make media-api >/tmp/demo-api.log 2>&1 & echo "  API starting on http://localhost:$PORT (log /tmp/demo-api.log)"; fi
if curl -s -o /dev/null "http://localhost:5173/"; then echo "  UI already running"
else nohup make ui >/tmp/demo-ui.log 2>&1 & echo "  UI starting on http://localhost:5173 (log /tmp/demo-ui.log)"; fi

echo "5/5 done. Open http://localhost:5173/ . Stop with: pkill -f demo.media_api.server; pkill -f vite"
