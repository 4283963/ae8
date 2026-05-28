import sqlite3
import time
import threading
from datetime import datetime, timedelta
from contextlib import contextmanager

import config


class Database:
    def __init__(self, db_path=None):
        self.db_path = db_path or config.DB_PATH
        self._lock = threading.Lock()
        self._init_db()
        self._migrate_db()

    @contextmanager
    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_db(self):
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS temperature_readings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp INTEGER NOT NULL,
                    temperature REAL NOT NULL,
                    success INTEGER NOT NULL,
                    error_message TEXT
                )
            ''')
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_timestamp 
                ON temperature_readings(timestamp)
            ''')
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS alarm_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp INTEGER NOT NULL,
                    alarm_type TEXT NOT NULL,
                    message TEXT NOT NULL,
                    acknowledged INTEGER DEFAULT 0
                )
            ''')

    def _migrate_db(self):
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute('''
                    ALTER TABLE temperature_readings 
                    ADD COLUMN heater_status INTEGER DEFAULT 0
                ''')
            except sqlite3.OperationalError:
                pass

    def insert_reading(self, temperature, success=True, error_message=None, heater_status=0):
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO temperature_readings 
                (timestamp, temperature, success, error_message, heater_status)
                VALUES (?, ?, ?, ?, ?)
            ''', (int(time.time()), temperature, 1 if success else 0, error_message, heater_status))

    def get_recent_readings(self, window_seconds):
        cutoff = int(time.time()) - window_seconds
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT timestamp, temperature, success, error_message, heater_status
                FROM temperature_readings
                WHERE timestamp >= ?
                ORDER BY timestamp ASC
            ''', (cutoff,))
            rows = cursor.fetchall()
            return [dict(row) for row in rows]

    def get_heater_active_readings(self, duration_seconds):
        cutoff = int(time.time()) - duration_seconds
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT timestamp, temperature, heater_status
                FROM temperature_readings
                WHERE timestamp >= ? AND success = 1
                ORDER BY timestamp ASC
            ''', (cutoff,))
            rows = cursor.fetchall()
            return [dict(row) for row in rows]

    def get_readings_between(self, start_time, end_time):
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT timestamp, temperature, success
                FROM temperature_readings
                WHERE timestamp >= ? AND timestamp <= ? AND success = 1
                ORDER BY timestamp ASC
            ''', (start_time, end_time))
            rows = cursor.fetchall()
            return [dict(row) for row in rows]

    def get_yesterday_readings(self):
        now = datetime.now()
        yesterday_start = datetime(now.year, now.month, now.day) - timedelta(days=1)
        yesterday_end = yesterday_start + timedelta(days=1)
        return self.get_readings_between(
            int(yesterday_start.timestamp()),
            int(yesterday_end.timestamp())
        )

    def get_last_successful_reading(self):
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT timestamp, temperature, heater_status
                FROM temperature_readings
                WHERE success = 1
                ORDER BY timestamp DESC
                LIMIT 1
            ''')
            row = cursor.fetchone()
            return dict(row) if row else None

    def insert_alarm(self, alarm_type, message):
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO alarm_events (timestamp, alarm_type, message)
                VALUES (?, ?, ?)
            ''', (int(time.time()), alarm_type, message))

    def get_last_alarm_time(self, alarm_type=None):
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            if alarm_type:
                cursor.execute('''
                    SELECT MAX(timestamp) as last_time
                    FROM alarm_events
                    WHERE alarm_type = ?
                ''', (alarm_type,))
            else:
                cursor.execute('''
                    SELECT MAX(timestamp) as last_time
                    FROM alarm_events
                ''')
            row = cursor.fetchone()
            return row['last_time'] if row else None

    def cleanup_old_data(self, days=30):
        cutoff = int(time.time()) - (days * 86400)
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                DELETE FROM temperature_readings WHERE timestamp < ?
            ''', (cutoff,))
