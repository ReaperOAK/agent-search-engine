#!/usr/bin/env bash
# Restart the local engine (development helper).
cd "$(dirname "$0")"
pid=$(netstat -ano 2>/dev/null | grep -E '127\.0\.0\.1:8787 .*LISTENING' | awk '{print $NF}' | head -1)
[ -n "${pid:-}" ] && taskkill //F //PID "$pid" >/dev/null
.venv/Scripts/python server.py --port 8787 > logs.txt 2>&1 &
for _ in $(seq 40); do (: > /dev/tcp/127.0.0.1/8787) 2>/dev/null && exit 0; sleep 0.5; done
cat logs.txt; exit 1
