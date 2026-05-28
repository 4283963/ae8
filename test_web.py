import os
import sys
import time
import threading
import json
import urllib.request
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import Database
from web_server import WebServer


def main():
    db = Database()

    yesterday = datetime.now() - timedelta(days=1)
    yesterday_start = int(datetime(yesterday.year, yesterday.month, yesterday.day).timestamp())

    for i in range(24):
        ts = yesterday_start + i * 3600
        temp = 24.0 + (i * 0.05)
        db.insert_reading(temp, True)

    db.insert_reading(25.5, True)

    print('测试数据已插入')
    print(f'当前温度: {db.get_last_successful_reading()}')
    print(f'昨日数据点: {len(db.get_yesterday_readings())}')

    web = WebServer(db, port=8089)
    web_thread = threading.Thread(target=web.start, daemon=True)
    web_thread.start()

    time.sleep(2)

    try:
        with urllib.request.urlopen('http://127.0.0.1:8089/health', timeout=5) as resp:
            data = resp.read().decode()
            print(f'✓ Health API: {data}')

        with urllib.request.urlopen('http://127.0.0.1:8089/api/current', timeout=5) as resp:
            data = resp.read().decode()
            print(f'✓ Current API: {data}')

        with urllib.request.urlopen('http://127.0.0.1:8089/api/yesterday', timeout=5) as resp:
            data = resp.read().decode()
            d = json.loads(data)
            print(f'✓ Yesterday API: 日期={d["date"]}, 点数={d["count"]}, 平均={d["avg_temp"]}°C, 最高={d["max_temp"]}°C, 最低={d["min_temp"]}°C')

        with urllib.request.urlopen('http://127.0.0.1:8089/', timeout=5) as resp:
            html = resp.read().decode()
            has_chart = 'chart.js' in html
            has_canvas = '<canvas id="tempChart"></canvas>' in html
            print(f'✓ 主页: {len(html)} bytes, Chart.js={has_chart}, Canvas={has_canvas}')

        print('\n✓ 所有 Web API 测试通过!')
        print('\n📊 Web 页面预览:')
        print('  - 主页: http://127.0.0.1:8089/')
        print('  - 当前温度 API: http://127.0.0.1:8089/api/current')
        print('  - 昨日数据 API: http://127.0.0.1:8089/api/yesterday')
    except Exception as e:
        print(f'✗ Web API 测试失败: {e}')
        import traceback
        traceback.print_exc()
    finally:
        web.stop()
        print('\n测试完成')

    if os.path.exists('temperature.db'):
        os.unlink('temperature.db')
        print('测试数据库已清理')


if __name__ == '__main__':
    main()
