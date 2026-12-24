#!/usr/bin/env bash
# 启动 EduAI 后端 + 前端，仅绑定 127.0.0.1。
# 用法：./start.sh [--backend-only]
# 远端服务器可配合 SSH 端口转发在本机访问。
#
# 注意：后台服务完全脱离当前终端（stdin/stdout/stderr 全部重定向），
# 因此脚本自身会正常退出，不会因为持有终端管道而挂起。
set -euo pipefail
cd "$(dirname "$0")"

ROOT="$(pwd)"
PY="$ROOT/.venv_linux/bin/python"
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
LOG_DIR="$ROOT/ml/results/logs"
RUN_DIR="$ROOT/.run"
mkdir -p "$LOG_DIR" "$RUN_DIR"

fail() { echo "[错误] $1" >&2; exit 1; }
BACKEND_ONLY=0
[ "${1:-}" = "--backend-only" ] && BACKEND_ONLY=1

[ -x "$PY" ] || fail "未找到 .venv_linux，请先运行 ./setup.sh"
[ "$BACKEND_ONLY" = "1" ] || [ -d "frontend/node_modules" ] || fail "未找到前端依赖，请先运行 ./setup.sh"
for f in ml/artifacts/ncf_best.pth ml/artifacts/mlp_best.pth ml/artifacts/id_mapping.json ml/artifacts/scaler.json ml/artifacts/model_config.json; do
  [ -f "$f" ] || fail "缺少模型文件 $f"
done

port_busy() {
  "$PY" - "$1" <<'EOF'
import socket, sys
s = socket.socket()
try:
    s.bind(("127.0.0.1", int(sys.argv[1])))
except OSError:
    sys.exit(1)
finally:
    s.close()
sys.exit(0)
EOF
}

health_ok() {
  "$PY" - "$1" <<'EOF'
import json, sys, urllib.request
try:
    with urllib.request.urlopen("http://127.0.0.1:%s/api/v1/health" % sys.argv[1], timeout=2) as r:
        sys.exit(0 if json.loads(r.read()).get("data") else 1)
except Exception:
    sys.exit(1)
EOF
}

port_busy "$BACKEND_PORT" || fail "端口 $BACKEND_PORT 已被占用，请先运行 ./stop.sh 或更换 BACKEND_PORT"
if [ "$BACKEND_ONLY" != "1" ]; then
  port_busy "$FRONTEND_PORT" || fail "端口 $FRONTEND_PORT 已被占用，请先运行 ./stop.sh 或更换 FRONTEND_PORT"
fi
[ -f "data/eduai.db" ] || echo "[提示] 未找到 data/eduai.db，将在首次启动时自动创建空库（无演示数据）。"

echo "启动后端 (端口 $BACKEND_PORT)..."
# 子 shell 用 exec 替换为 uvicorn 进程本身，因此 $! 即服务进程 PID；输出全部重定向到日志。
( cd backend && exec nohup "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port "$BACKEND_PORT" \
    > "$LOG_DIR/uvicorn.log" 2>&1 < /dev/null ) &
echo $! > "$RUN_DIR/backend.pid"

if [ "$BACKEND_ONLY" != "1" ]; then
  echo "启动前端 (端口 $FRONTEND_PORT)..."
  ( cd frontend && exec nohup npx vite --host 127.0.0.1 --port "$FRONTEND_PORT" \
      > "$LOG_DIR/vite.log" 2>&1 < /dev/null ) &
  echo $! > "$RUN_DIR/frontend.pid"
fi

echo "等待后端健康检查..."
for _ in $(seq 1 60); do
  if health_ok "$BACKEND_PORT"; then
    echo "后端已就绪。"
    break
  fi
  sleep 2
done

echo
echo "前端页面： http://127.0.0.1:$FRONTEND_PORT"
echo "接口文档： http://127.0.0.1:$BACKEND_PORT/docs"
echo "健康检查： http://127.0.0.1:$BACKEND_PORT/api/v1/health"
echo "日志目录： $LOG_DIR"
echo "演示账号（密码均为 EduAI@123）：student / teacher / admin"
echo "停止服务： ./stop.sh"
exit 0
