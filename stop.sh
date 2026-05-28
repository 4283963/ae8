#!/bin/bash

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

PID_FILE="monitor.pid"

if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if kill -0 "$PID" 2>/dev/null; then
        echo "停止温度监控服务，PID: $PID"
        kill "$PID"
        sleep 2
        if kill -0 "$PID" 2>/dev/null; then
            echo "强制停止进程..."
            kill -9 "$PID"
        fi
        echo "服务已停止"
    else
        echo "进程 $PID 不存在"
    fi
    rm -f "$PID_FILE"
else
    echo "未找到 PID 文件，服务可能未运行"
fi
