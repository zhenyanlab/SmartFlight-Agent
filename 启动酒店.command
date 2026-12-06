#!/bin/zsh
set -e
cd "${0:A:h}/backend"
if [[ ! -x .venv-hotels/bin/uvicorn ]]; then
  uv venv .venv-hotels
  uv pip install --python .venv-hotels/bin/python -r requirements-hotels.txt
fi
exec .venv-hotels/bin/python -m uvicorn hotel_api:app --host 127.0.0.1 --port 8002
