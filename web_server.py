import logging
import json
import time
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

import config

logger = logging.getLogger(__name__)


class TemperatureHTTPHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        logger.info(f"HTTP {args[0]} {format % args}")

    def do_GET(self):
        parsed = urlparse(self.path)

        if parsed.path == '/' or parsed.path == '/index.html':
            self._serve_html()
        elif parsed.path == '/api/yesterday':
            self._serve_yesterday_data()
        elif parsed.path == '/api/current':
            self._serve_current_data()
        elif parsed.path == '/health':
            self._serve_health()
        else:
            self._send_response(404, "Not Found", "text/plain")

    def _serve_html(self):
        html_content = self._generate_html()
        self._send_response(200, html_content, "text/html; charset=utf-8")

    def _serve_yesterday_data(self):
        readings = self.server.db.get_yesterday_readings()
        data = {
            "date": (datetime.fromtimestamp(readings[0]['timestamp']).strftime("%Y-%m-%d")
                     if readings else "无数据"),
            "readings": readings,
            "count": len(readings),
            "avg_temp": round(sum(r['temperature'] for r in readings) / len(readings), 2) if readings else 0,
            "max_temp": round(max(r['temperature'] for r in readings), 2) if readings else 0,
            "min_temp": round(min(r['temperature'] for r in readings), 2) if readings else 0
        }
        self._send_response(200, json.dumps(data, ensure_ascii=False), "application/json")

    def _serve_current_data(self):
        last_reading = self.server.db.get_last_successful_reading()
        data = {
            "timestamp": last_reading['timestamp'] if last_reading else 0,
            "temperature": last_reading['temperature'] if last_reading else 0,
            "time_str": (datetime.fromtimestamp(last_reading['timestamp']).strftime("%Y-%m-%d %H:%M:%S")
                         if last_reading else "无数据")
        }
        self._send_response(200, json.dumps(data, ensure_ascii=False), "application/json")

    def _serve_health(self):
        self._send_response(200, json.dumps({"status": "ok"}), "application/json")

    def _send_response(self, status_code, content, content_type):
        content_bytes = content.encode('utf-8') if isinstance(content, str) else content
        self.send_response(status_code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', len(content_bytes))
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        self.wfile.write(content_bytes)

    def _generate_html(self):
        return '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>鱼苗孵化室 - 温度监控</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container {
            max-width: 1000px;
            margin: 0 auto;
        }
        .header {
            text-align: center;
            color: white;
            margin-bottom: 30px;
        }
        .header h1 {
            font-size: 2rem;
            font-weight: 600;
            margin-bottom: 10px;
        }
        .current-card {
            background: white;
            border-radius: 16px;
            padding: 30px;
            margin-bottom: 20px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.2);
            text-align: center;
        }
        .current-temp {
            font-size: 4rem;
            font-weight: 700;
            color: #333;
            margin: 20px 0;
        }
        .current-temp .unit {
            font-size: 2rem;
            color: #666;
        }
        .current-time {
            color: #888;
            font-size: 1rem;
        }
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 15px;
            margin-bottom: 20px;
        }
        .stat-card {
            background: white;
            border-radius: 12px;
            padding: 20px;
            text-align: center;
            box-shadow: 0 4px 15px rgba(0,0,0,0.1);
        }
        .stat-label {
            color: #888;
            font-size: 0.9rem;
            margin-bottom: 8px;
        }
        .stat-value {
            font-size: 1.8rem;
            font-weight: 600;
            color: #333;
        }
        .chart-container {
            background: white;
            border-radius: 16px;
            padding: 30px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.2);
        }
        .chart-title {
            font-size: 1.3rem;
            font-weight: 600;
            color: #333;
            margin-bottom: 20px;
            text-align: center;
        }
        .refresh-btn {
            display: block;
            margin: 20px auto 0;
            padding: 12px 30px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            border: none;
            border-radius: 8px;
            font-size: 1rem;
            cursor: pointer;
            transition: transform 0.2s;
        }
        .refresh-btn:hover {
            transform: translateY(-2px);
        }
        .status-dot {
            display: inline-block;
            width: 12px;
            height: 12px;
            border-radius: 50%;
            margin-right: 8px;
        }
        .status-online { background: #10b981; }
        .status-offline { background: #ef4444; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🐟 鱼苗孵化室温度监控</h1>
            <p>实时监测水温变化</p>
        </div>

        <div class="current-card">
            <div class="status-dot status-online" id="statusDot"></div>
            <span id="statusText" style="color:#666;">在线</span>
            <div class="current-temp">
                <span id="currentTemp">--</span>
                <span class="unit">°C</span>
            </div>
            <div class="current-time" id="currentTime">加载中...</div>
        </div>

        <div class="stats-grid" id="statsGrid">
            <div class="stat-card">
                <div class="stat-label">日期</div>
                <div class="stat-value" id="statsDate">--</div>
            </div>
            <div class="stat-card">
                <div class="stat-label">采样数</div>
                <div class="stat-value" id="statsCount">--</div>
            </div>
            <div class="stat-card">
                <div class="stat-label">平均温度</div>
                <div class="stat-value" id="statsAvg">--</div>
            </div>
            <div class="stat-card">
                <div class="stat-label">最高温度</div>
                <div class="stat-value" id="statsMax" style="color:#ef4444;">--</div>
            </div>
            <div class="stat-card">
                <div class="stat-label">最低温度</div>
                <div class="stat-value" id="statsMin" style="color:#3b82f6;">--</div>
            </div>
        </div>

        <div class="chart-container">
            <div class="chart-title" id="chartTitle">昨日温度曲线</div>
            <canvas id="tempChart"></canvas>
            <button class="refresh-btn" onclick="loadData()">刷新数据</button>
        </div>
    </div>

    <script>
        let chart = null;

        function initChart() {
            const ctx = document.getElementById('tempChart').getContext('2d');
            chart = new Chart(ctx, {
                type: 'line',
                data: {
                    labels: [],
                    datasets: [{
                        label: '水温 (°C)',
                        data: [],
                        borderColor: '#667eea',
                        backgroundColor: 'rgba(102, 126, 234, 0.1)',
                        fill: true,
                        tension: 0.4,
                        pointRadius: 2,
                        pointHoverRadius: 5
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: true,
                    aspectRatio: 2,
                    plugins: {
                        legend: { display: true, position: 'top' },
                        tooltip: {
                            mode: 'index',
                            intersect: false,
                            callbacks: {
                                label: function(context) {
                                    return context.parsed.y.toFixed(2) + ' °C';
                                }
                            }
                        }
                    },
                    scales: {
                        x: {
                            display: true,
                            title: { display: true, text: '时间' },
                            ticks: { maxTicksLimit: 12 }
                        },
                        y: {
                            display: true,
                            title: { display: true, text: '温度 (°C)' }
                        }
                    },
                    interaction: {
                        mode: 'nearest',
                        axis: 'x',
                        intersect: false
                    }
                }
            });
        }

        function pad(n) { return n < 10 ? '0' + n : '' + n; }

        function formatTime(ts) {
            if (!ts || ts <= 0) return '--:--';
            var d = new Date(ts * 1000);
            if (isNaN(d.getTime())) return '--:--';
            return pad(d.getHours()) + ':' + pad(d.getMinutes());
        }

        async function loadData() {
            try {
                const [currentRes, yesterdayRes] = await Promise.all([
                    fetch('/api/current'),
                    fetch('/api/yesterday')
                ]);

                if (!currentRes.ok || !yesterdayRes.ok) {
                    throw new Error('API 响应异常');
                }

                const current = await currentRes.json();
                const yesterday = await yesterdayRes.json();

                if (current && current.timestamp > 0) {
                    const now = Math.floor(Date.now() / 1000);
                    const isOnline = (now - current.timestamp) < 120;
                    document.getElementById('currentTemp').textContent = Number(current.temperature).toFixed(2);
                    document.getElementById('currentTime').textContent = '更新时间: ' + (current.time_str || '未知');
                    document.getElementById('statusDot').className = 'status-dot ' + (isOnline ? 'status-online' : 'status-offline');
                    document.getElementById('statusText').textContent = isOnline ? '在线' : '离线';
                } else {
                    document.getElementById('currentTemp').textContent = '--';
                    document.getElementById('currentTime').textContent = '暂无数据';
                }

                document.getElementById('statsDate').textContent = yesterday.date || '--';
                document.getElementById('statsCount').textContent = yesterday.count || 0;
                document.getElementById('statsAvg').textContent = (yesterday.avg_temp || 0).toFixed(2) + ' °C';
                document.getElementById('statsMax').textContent = (yesterday.max_temp || 0).toFixed(2) + ' °C';
                document.getElementById('statsMin').textContent = (yesterday.min_temp || 0).toFixed(2) + ' °C';

                if (yesterday.readings && yesterday.readings.length > 0) {
                    chart.data.labels = yesterday.readings.map(function(r) { return formatTime(r.timestamp); });
                    chart.data.datasets[0].data = yesterday.readings.map(function(r) { return r.temperature; });
                    chart.update();
                }

                document.getElementById('chartTitle').textContent =
                    (yesterday.date || '--') + ' 温度曲线 (' + (yesterday.count || 0) + ' 个采样点)';

            } catch (e) {
                console.error('加载数据失败:', e);
            }
        }

        document.addEventListener('DOMContentLoaded', function() {
            initChart();
            loadData();
            setInterval(loadData, 60000);
        });
    </script>
</body>
</html>
'''


class ThreadedHTTPServer(HTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address, RequestHandlerClass, db=None):
        super().__init__(server_address, RequestHandlerClass)
        self.db = db


class WebServer:
    def __init__(self, db, host=None, port=None):
        self.db = db
        self.host = host or config.WEB_HOST
        self.port = port or config.WEB_PORT
        self.server = None

    def start(self):
        self.server = ThreadedHTTPServer(
            (self.host, self.port),
            TemperatureHTTPHandler,
            db=self.db
        )
        logger.info(f"Web 服务器启动在 http://{self.host}:{self.port}")
        try:
            self.server.serve_forever()
        except Exception as e:
            logger.error(f"Web 服务器异常: {e}")
        finally:
            self.server.server_close()

    def stop(self):
        if self.server:
            self.server.shutdown()
