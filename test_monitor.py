import os
import sys
import time
import tempfile
import sqlite3
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
from database import Database
from alarm_detector import AlarmDetector


def test_database():
    print("=" * 50)
    print("测试数据库模块...")

    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db_path = f.name

    try:
        db = Database(db_path)

        db.insert_reading(25.5, True, heater_status=1)
        time.sleep(0.1)
        db.insert_reading(25.7, True, heater_status=0)
        time.sleep(0.1)
        db.insert_reading(0, False, "Connection timeout")

        readings = db.get_recent_readings(60)
        assert len(readings) == 3, f"应该有3条记录，实际有{len(readings)}条"
        assert readings[0]['temperature'] == 25.5
        assert readings[0]['heater_status'] == 1
        assert readings[1]['heater_status'] == 0
        assert readings[2]['success'] == 0
        print("  ✓ 插入和查询测试通过")

        last = db.get_last_successful_reading()
        assert last['temperature'] == 25.7
        assert 'heater_status' in last
        print("  ✓ 最后成功读取测试通过")

        now = int(time.time())
        yesterday_start = now - 86400
        db.insert_reading(24.0, True, heater_status=1)
        readings_between = db.get_readings_between(yesterday_start, now + 60)
        assert len(readings_between) >= 2
        print("  ✓ 时间范围查询测试通过")

        db.insert_alarm('heater_fault', '加热棒故障')
        last_alarm = db.get_last_alarm_time('heater_fault')
        assert last_alarm is not None
        print("  ✓ 报警记录测试通过")

        for i in range(10):
            ts = now - 7200 + i * 600
            db.insert_reading(24.0 + i * 0.01, True, heater_status=1)
        heater_readings = db.get_heater_active_readings(7200)
        assert len(heater_readings) >= 5
        print("  ✓ 加热棒活跃数据查询通过")

        time.sleep(1.1)
        db.cleanup_old_data(days=0)
        readings_after = db.get_recent_readings(86400)
        assert len(readings_after) == 0
        print("  ✓ 数据清理测试通过")

        print("✓ 数据库模块所有测试通过")

    finally:
        if os.path.exists(db_path):
            os.unlink(db_path)


def test_alarm_detector():
    print("=" * 50)
    print("测试报警检测模块...")

    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db_path = f.name

    try:
        db = Database(db_path)
        detector = AlarmDetector(db, fluctuation_window=300,
                                 fluctuation_threshold=1.5,
                                 max_offline_seconds=120,
                                 alarm_cooldown=10,
                                 target_temperature=26.0,
                                 heater_fault_duration=7200,
                                 heater_stuck_temp_delta=0.3)

        offline, msg = detector.check_offline()
        assert offline is True
        assert "从未成功读取" in msg
        print("  ✓ 无数据时断线检测通过")

        now = int(time.time())
        for i, temp in enumerate([25.0, 25.1, 25.2]):
            ts = now - 60 + i
            with sqlite3.connect(db_path) as conn:
                conn.execute('''
                    INSERT INTO temperature_readings 
                    (timestamp, temperature, success, error_message, heater_status)
                    VALUES (?, ?, 1, NULL, 0)
                ''', (ts, temp,))

        offline, msg = detector.check_offline()
        assert offline is False
        print("  ✓ 有数据时断线检测通过")

        fluct, msg = detector.check_fluctuation()
        assert fluct is False
        print("  ✓ 正常波动检测通过")

        old_ts = now - 300
        with sqlite3.connect(db_path) as conn:
            conn.execute('''
                INSERT INTO temperature_readings 
                (timestamp, temperature, success, error_message, heater_status)
                VALUES (?, ?, 1, NULL, 0)
            ''', (old_ts, 23.0,))

        fluct, msg = detector.check_fluctuation()
        assert fluct is True
        assert "波动" in msg
        print("  ✓ 异常波动检测通过")

        with sqlite3.connect(db_path) as conn:
            conn.execute('DELETE FROM temperature_readings')
            conn.execute('''
                INSERT INTO temperature_readings 
                (timestamp, temperature, success, error_message, heater_status)
                VALUES (?, ?, 1, NULL, 0)
            ''', (now - 200, 25.0,))

        offline, msg = detector.check_offline()
        assert offline is True
        assert "200 秒" in msg
        print("  ✓ 超时断线检测通过")

        alarms = detector.check_all()
        assert len(alarms) == 1
        assert alarms[0][0] == 'offline'
        print("  ✓ 综合检测通过")

        print("✓ 报警检测模块所有测试通过")

    finally:
        if os.path.exists(db_path):
            os.unlink(db_path)


def test_heater_fault_detector():
    print("=" * 50)
    print("测试加热故障预警模块...")

    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db_path = f.name

    try:
        db = Database(db_path)
        detector = AlarmDetector(db, alarm_cooldown=1,
                                 target_temperature=26.0,
                                 heater_fault_duration=7200,
                                 heater_stuck_temp_delta=0.3)

        now = int(time.time())
        fault_start = now - 7200

        for i in range(120):
            ts = fault_start + i * 60
            temp = 23.5 + (i * 0.001)
            with sqlite3.connect(db_path) as conn:
                conn.execute('''
                    INSERT INTO temperature_readings 
                    (timestamp, temperature, success, error_message, heater_status)
                    VALUES (?, ?, 1, NULL, 1)
                ''', (ts, temp,))

        heater_fault, msg = detector.check_heater_fault()
        assert heater_fault is True
        assert "加热故障" in msg
        assert "加热棒" in msg
        print("  ✓ 加热故障检测通过")

        db2 = Database(tempfile.NamedTemporaryFile(suffix='.db', delete=False).name)
        detector2 = AlarmDetector(db2, alarm_cooldown=1,
                                  target_temperature=26.0,
                                  heater_fault_duration=7200,
                                  heater_stuck_temp_delta=0.3)

        for i in range(120):
            ts = fault_start + i * 60
            temp = 23.5 + (i * 0.001)
            heater = 0 if i % 2 == 0 else 1
            with sqlite3.connect(db2.db_path) as conn:
                conn.execute('''
                    INSERT INTO temperature_readings 
                    (timestamp, temperature, success, error_message, heater_status)
                    VALUES (?, ?, 1, NULL, ?)
                ''', (ts, temp, heater))

        heater_fault2, _ = detector2.check_heater_fault()
        assert heater_fault2 is False
        print("  ✓ 加热棒间歇性工作时不误报通过")

        db3 = Database(tempfile.NamedTemporaryFile(suffix='.db', delete=False).name)
        detector3 = AlarmDetector(db3, alarm_cooldown=1,
                                  target_temperature=26.0,
                                  heater_fault_duration=7200,
                                  heater_stuck_temp_delta=0.3)

        for i in range(120):
            ts = fault_start + i * 60
            temp = 23.5 + (i * 0.05)
            with sqlite3.connect(db3.db_path) as conn:
                conn.execute('''
                    INSERT INTO temperature_readings 
                    (timestamp, temperature, success, error_message, heater_status)
                    VALUES (?, ?, 1, NULL, 1)
                ''', (ts, temp,))

        heater_fault3, _ = detector3.check_heater_fault()
        assert heater_fault3 is False
        print("  ✓ 温度持续上升时不误报通过")

        db4 = Database(tempfile.NamedTemporaryFile(suffix='.db', delete=False).name)
        detector4 = AlarmDetector(db4, alarm_cooldown=1,
                                  target_temperature=26.0,
                                  heater_fault_duration=7200,
                                  heater_stuck_temp_delta=0.3)

        for i in range(120):
            ts = fault_start + i * 60
            temp = 26.5 + (i * 0.001)
            with sqlite3.connect(db4.db_path) as conn:
                conn.execute('''
                    INSERT INTO temperature_readings 
                    (timestamp, temperature, success, error_message, heater_status)
                    VALUES (?, ?, 1, NULL, 1)
                ''', (ts, temp,))

        heater_fault4, _ = detector4.check_heater_fault()
        assert heater_fault4 is False
        print("  ✓ 温度已达标时不误报通过")

        print("✓ 加热故障预警模块所有测试通过")

    finally:
        for path in [db_path, db2.db_path, db3.db_path, db4.db_path]:
            if os.path.exists(path):
                os.unlink(path)


def test_temperature_parser():
    print("=" * 50)
    print("测试温度解析逻辑...")

    from temperature_reader import TemperatureReader

    reader = TemperatureReader(api_url="http://test")

    test_cases = [
        ({'temperature': 25.5}, 25.5),
        ({'temp': 26}, 26.0),
        ({'water_temp': '24.5'}, 24.5),
        ({'value': 27.3}, 27.3),
        ({'t': 25}, 25.0),
        ({'data': {'temp': 25.5}}, 25.5),
        (25.5, 25.5),
        (26, 26.0),
        ("24.5", 24.5),
    ]

    for data, expected in test_cases:
        result = reader._parse_temperature(data)
        assert abs(result - expected) < 0.001, f"解析 {data} 失败: 期望 {expected}, 实际 {result}"

    print("  ✓ 温度解析测试通过")

    try:
        reader._parse_temperature({'invalid': 'data'})
        assert False, "应该抛出异常"
    except ValueError:
        pass
    print("  ✓ 无效数据异常测试通过")

    heater_cases = [
        ({'heater_status': 1}, 1),
        ({'heater_status': 0}, 0),
        ({'heater': True}, 1),
        ({'heater': False}, 0),
        ({'heater_on': 'on'}, 1),
        ({'heater_on': 'off'}, 0),
        ({'heating': 'true'}, 1),
        ({'heating': 'false'}, 0),
        ({'relay_status': '1'}, 1),
        ({'relay_status': '0'}, 0),
        ({'heater_state': 'working'}, 1),
        ({'heater_state': 'idle'}, 0),
        ({}, 0),
        ({'data': {'heater': 1}}, 1),
    ]

    for data, expected in heater_cases:
        result = reader._parse_heater_status(data)
        assert result == expected, f"解析 {data} 失败: 期望 {expected}, 实际 {result}"

    print("  ✓ 加热棒状态解析测试通过")

    print("✓ 温度解析所有测试通过")


def test_web_api():
    print("=" * 50)
    print("测试 Web API 模块...")

    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db_path = f.name

    try:
        db = Database(db_path)

        now = int(time.time())
        yesterday = datetime.now() - timedelta(days=1)
        yesterday_start = int(datetime(yesterday.year, yesterday.month, yesterday.day).timestamp())

        for i in range(10):
            ts = yesterday_start + i * 3600
            temp = 24.0 + i * 0.1
            with sqlite3.connect(db_path) as conn:
                conn.execute('''
                    INSERT INTO temperature_readings 
                    (timestamp, temperature, success, error_message, heater_status)
                    VALUES (?, ?, 1, NULL, 1)
                ''', (ts, temp,))

        db.insert_reading(25.5, True, heater_status=0)

        readings = db.get_yesterday_readings()
        assert len(readings) == 10
        avg = sum(r['temperature'] for r in readings) / len(readings)
        assert abs(avg - 24.45) < 0.01
        print("  ✓ 昨日数据查询通过")

        last = db.get_last_successful_reading()
        assert last['temperature'] == 25.5
        print("  ✓ 当前数据查询通过")

        print("✓ Web API 模块所有测试通过")

    finally:
        if os.path.exists(db_path):
            os.unlink(db_path)


def main():
    print("\n" + "=" * 50)
    print("鱼苗孵化室温度监控系统 - 功能测试")
    print("=" * 50)

    try:
        test_database()
        test_alarm_detector()
        test_heater_fault_detector()
        test_temperature_parser()
        test_web_api()

        print("\n" + "=" * 50)
        print("✓ 所有测试通过！系统功能正常")
        print("=" * 50)
        return 0
    except AssertionError as e:
        print(f"\n✗ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return 1
    except Exception as e:
        print(f"\n✗ 发生异常: {e}")
        import traceback
        traceback.print_exc()
        return 2


if __name__ == "__main__":
    sys.exit(main())
