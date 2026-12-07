#!/bin/zsh
cd "${0:A:h}/backend" || exit 1
export SMARTFLIGHT_SIMULATION="${1:-success}"
export SMARTFLIGHT_SIM_PORT="${2:-8010}"
export SMARTFLIGHT_SUPPLIER_URL="${SMARTFLIGHT_SUPPLIER_URL:-http://127.0.0.1:8020/api/v1/$SMARTFLIGHT_SIMULATION}"
export PYTHONPATH="$PWD/src"
exec .venv/bin/python - <<'PY'
import os
from getpass import getpass
import uvicorn

if not os.getenv("DEEPSEEK_API_KEY"):
    os.environ["DEEPSEEK_API_KEY"] = getpass("DeepSeek API Key: ").strip()
if not os.environ["DEEPSEEK_API_KEY"] or not os.environ["SMARTFLIGHT_SIMULATION"]:
    raise SystemExit("需要模型密钥和模拟场景")
uvicorn.run("smartflight.main:app", host="127.0.0.1", port=int(os.environ["SMARTFLIGHT_SIM_PORT"]))
PY
