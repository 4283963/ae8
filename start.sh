#!/bin/bash

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ -f .env ]; then
    export $(cat .env | grep -v '^#' | xargs)
fi

if [ ! -d "venv" ]; then
    echo "创建虚拟环境..."
    python3 -m venv venv
fi

source venv/bin/activate

pip install -q -r requirements.txt

PID_FILE="monitor.pid"

if [ -f "$PID_FILE" ]; then
    OLD_PID=$(cat "$PID_FILE")
    if kill -0 "$OLD_PID" 2>/dev/null; then
        echo "停止旧进程 $OLD_PID..."
        kill "$OLD_PID"
        sleep 2
    fi
    rm -f "$PID_FILE"
fi

echo "启动温度监控服务..."
nohup python monitor.py > /dev/null 2>&1 &
echo $! > "$PID_FILE"

echo "服务已启动，PID: $(cat $PID_FILE)"
echo "Web 界面: http://localhost:${WEB_PORT:-8080}"
echo "日志文件: ${LOG_FILE:-temperature_monitor.log}"
