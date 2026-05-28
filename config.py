import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

TEMPERATURE_API_URL = os.getenv("TEMPERATURE_API_URL", "http://192.168.1.100/status")
HTTP_TIMEOUT = int(os.getenv("HTTP_TIMEOUT", 5))

POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", 60))

FLUCTUATION_WINDOW = int(os.getenv("FLUCTUATION_WINDOW", 300))
FLUCTUATION_THRESHOLD = float(os.getenv("FLUCTUATION_THRESHOLD", 1.5))

TARGET_TEMPERATURE = float(os.getenv("TARGET_TEMPERATURE", 26.0))
HEATER_FAULT_DURATION = int(os.getenv("HEATER_FAULT_DURATION", 7200))
HEATER_STUCK_TEMP_DELTA = float(os.getenv("HEATER_STUCK_TEMP_DELTA", 0.3))

MAX_OFFLINE_SECONDS = int(os.getenv("MAX_OFFLINE_SECONDS", 120))

ALARM_COOLDOWN = int(os.getenv("ALARM_COOLDOWN", 600))

DB_PATH = os.getenv("DB_PATH", os.path.join(BASE_DIR, "temperature.db"))

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

WECOM_WEBHOOK_URL = os.getenv("WECOM_WEBHOOK_URL", "")

WEB_HOST = os.getenv("WEB_HOST", "0.0.0.0")
WEB_PORT = int(os.getenv("WEB_PORT", 8080))

LOG_FILE = os.getenv("LOG_FILE", os.path.join(BASE_DIR, "temperature_monitor.log"))
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
