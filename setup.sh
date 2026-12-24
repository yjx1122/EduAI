#!/usr/bin/env bash
# EduAI 环境初始化（Linux/macOS）：所有依赖都安装到项目目录内部。
# 用法：./setup.sh            （兼容中文/空格路径）
#       SKIP_FRONTEND=1 ./setup.sh   （只准备后端）
set -euo pipefail
cd "$(dirname "$0")"

ROOT="$(pwd)"
echo "项目目录：$ROOT"

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "[错误] 未找到 Python（$PYTHON）。请先安装 Python 3.10 及以上版本。" >&2
  exit 1
fi
PY_VERSION="$("$PYTHON" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
echo "Python: $("$PYTHON" --version) ($PY_VERSION)"

if [ ! -d "backend" ] || [ ! -d "frontend" ] || [ ! -d "ml" ]; then
  echo "[错误] 目录不完整：缺少 backend/、frontend/ 或 ml/。" >&2
  exit 1
fi

VENV=".venv_linux"
if [ -x "$VENV/bin/python" ]; then
  echo "[1/4] 复用已有虚拟环境 $VENV"
else
  echo "[1/4] 创建虚拟环境 $VENV"
  "$PYTHON" -m venv "$VENV"
fi
# shellcheck disable=SC1091
source "$VENV/bin/activate"

export PIP_CACHE_DIR="$ROOT/.cache/pip"
mkdir -p "$PIP_CACHE_DIR"

echo "[2/4] 安装后端依赖 backend/requirements.txt"
python -m pip install -q --upgrade pip
python -m pip install -q -r backend/requirements.txt
if [ "${INSTALL_ML:-1}" = "1" ]; then
  echo "      安装深度学习依赖 backend/requirements-ml.txt（CPU 推理）"
  python -m pip install -q -r backend/requirements-ml.txt
fi

if [ "${SKIP_FRONTEND:-0}" != "1" ]; then
  if ! command -v npm >/dev/null 2>&1; then
    echo "[错误] 未找到 npm。请安装 Node.js 22 及以上版本后重试。" >&2
    exit 1
  fi
  NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0)"
  if [ "$NODE_MAJOR" -lt 18 ]; then
    echo "[错误] 当前 Node $(node --version) 低于 Vite 6 要求的 18，请升级到 Node 22。" >&2
    exit 1
  fi
  echo "[3/4] 安装前端依赖（npm ci，使用 package-lock.json）"
  export npm_config_cache="$ROOT/.cache/npm"
  ( cd frontend && if [ -f package-lock.json ]; then npm ci --no-audit --no-fund; else npm install --no-audit --no-fund; fi )
else
  echo "[3/4] 跳过前端依赖"
fi

echo "[4/4] 检查演示数据"
if [ -f data/eduai.db ]; then
  echo "      已存在 data/eduai.db，跳过初始化（不会覆盖已有数据）"
else
  mkdir -p data
  python scripts/seed_data.py
fi

echo
echo "环境准备完成。"
echo "启动服务：./start.sh    停止服务：./stop.sh"
