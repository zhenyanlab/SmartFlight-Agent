#!/bin/zsh
cd "${0:A:h}/backend" || exit 1
export PYTHONPATH="$PWD/src"
exec .venv/bin/python - <<'PY'
from getpass import getpass
import os, socket, subprocess, time, atexit
import uvicorn

key = getpass("请输入新 DeepSeek API Key（输入隐藏，回车确认）：").strip()
if not key.startswith("sk-") or not key[3:].isalnum():
    raise SystemExit("密钥格式有误，请检查是否多复制了符号。")
def ready():
    with socket.socket() as sock:
        return sock.connect_ex(("127.0.0.1",8002)) == 0

if not ready():
    hotel = subprocess.Popen(["../启动酒店.command"], env={k:v for k,v in os.environ.items()
                             if k not in ("DEEPSEEK_API_KEY","OPENAI_API_KEY","SMTP_PASSWORD")})
    atexit.register(hotel.terminate)
    for _ in range(100):
        if ready() or hotel.poll() is not None:
            break
        time.sleep(.1)
os.environ["DEEPSEEK_API_KEY"] = key
print("服务启动成功后请访问 http://127.0.0.1:8001 ，按 Ctrl+C 停止。")
uvicorn.run("smartflight.main:app", host="127.0.0.1", port=8001)
PY
