#!/usr/bin/env bash
# 停止本项目通过 start.sh 启动的进程（只按 .run/*.pid，不按进程名批量结束）。
set -euo pipefail
cd "$(dirname "$0")"

RUN_DIR="$PWD/.run"
stop_one() {
  local name="$1" pid_file="$RUN_DIR/$1.pid"
  if [ ! -f "$pid_file" ]; then
    echo "$name：未发现 PID 文件，跳过"
    return
  fi
  local pid
  pid="$(cat "$pid_file")"
  if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
    # 终止整个进程组（npm/npx 会派生子进程）。
    kill -- "-$pid" 2>/dev/null || kill "$pid" 2>/dev/null || true
    for _ in $(seq 1 15); do
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.5
    done
    kill -0 "$pid" 2>/dev/null && kill -9 -- "-$pid" 2>/dev/null || true
    echo "$name：已停止 (pid $pid)"
  else
    echo "$name：进程不存在 (pid ${pid:-空})"
  fi
  rm -f "$pid_file"
}

stop_one backend
stop_one frontend
echo "完成。只停止了本项目记录的进程。"
