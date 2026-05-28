import logging
import signal
import sys
import time
import threading
import os
from logging.handlers import RotatingFileHandler

import config
from database import Database
from temperature_reader import TemperatureReader
from alarm_detector import AlarmDetector
from alarm_sender import AlarmSender
from web_server import WebServer


def setup_logging():
    log_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, config.LOG_LEVEL.upper()))

    file_handler = RotatingFileHandler(
        config.LOG_FILE, maxBytes=5 * 1024 * 1024, backupCount=3
    )
    file_handler.setFormatter(log_formatter)
    root_logger.addHandler(file_handler)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(log_formatter)
    root_logger.addHandler(console_handler)


class TemperatureMonitor:
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.db = Database()
        self.reader = TemperatureReader()
        self.detector = AlarmDetector(self.db)
        self.alarm_sender = AlarmSender()
        self.web_server = WebServer(self.db)
        self.running = False

    def start(self):
        self.logger.info("启动温度监控服务...")
        self.running = True

        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

        web_thread = threading.Thread(target=self._run_web_server, daemon=True)
        web_thread.start()

        self._run_monitor_loop()

    def _run_web_server(self):
        try:
            self.web_server.start()
        except Exception as e:
            self.logger.error(f"Web 服务器启动失败: {e}")

    def _run_monitor_loop(self):
        cycle_count = 0

        while self.running:
            cycle_count += 1

            try:
                temperature, success, error, heater_status = self.reader.read()
                self.db.insert_reading(
                    temperature or 0, success, error, heater_status
                )

                alarms = self.detector.check_all()
                for alarm_type, message in alarms:
                    try:
                        self.db.insert_alarm(alarm_type, message)
                        self.alarm_sender.send_async(message)
                    except Exception as inner_e:
                        self.logger.error(f"处理报警时异常: {inner_e}", exc_info=True)

                if cycle_count % 1440 == 0:
                    try:
                        self.db.cleanup_old_data(days=30)
                    except Exception as cleanup_e:
                        self.logger.error(f"清理旧数据异常: {cleanup_e}")

            except Exception as e:
                self.logger.error(f"监控循环异常: {e}", exc_info=True)

            self._sleep_until_next_cycle()

        self.logger.info("温度监控服务已停止")

    def _sleep_until_next_cycle(self):
        elapsed = int(time.time()) % config.POLL_INTERVAL
        sleep_time = config.POLL_INTERVAL - elapsed
        if sleep_time <= 0:
            sleep_time = config.POLL_INTERVAL

        end_time = time.time() + sleep_time
        while self.running and time.time() < end_time:
            time.sleep(min(1, end_time - time.time()))

    def _signal_handler(self, signum, frame):
        self.logger.info(f"收到信号 {signum}, 正在停止服务...")
        self.running = False
        try:
            AlarmSender.shutdown()
        except Exception:
            pass


def main():
    try:
        from dotenv import load_dotenv
        env_path = os.path.join(config.BASE_DIR, '.env')
        if os.path.exists(env_path):
            load_dotenv(env_path)
    except ImportError:
        pass

    setup_logging()

    monitor = TemperatureMonitor()
    monitor.start()


if __name__ == "__main__":
    main()
