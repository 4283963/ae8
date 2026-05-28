import logging
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

import config

logger = logging.getLogger(__name__)


class AlarmSender:
    _executor = None
    _executor_lock = threading.Lock()

    @classmethod
    def _get_executor(cls):
        if cls._executor is None:
            with cls._executor_lock:
                if cls._executor is None:
                    cls._executor = ThreadPoolExecutor(
                        max_workers=4,
                        thread_name_prefix="alarm-sender"
                    )
        return cls._executor

    def __init__(self, telegram_token=None, telegram_chat_id=None, wecom_webhook=None):
        self.telegram_token = telegram_token or config.TELEGRAM_BOT_TOKEN
        self.telegram_chat_id = telegram_chat_id or config.TELEGRAM_CHAT_ID
        self.wecom_webhook = wecom_webhook or config.WECOM_WEBHOOK_URL

    def send_async(self, message):
        executor = self._get_executor()
        future = executor.submit(self._do_send, message)
        future.add_done_callback(self._on_send_complete)
        logger.debug("报警推送任务已提交到线程池")

    def send(self, message):
        return self._do_send(message)

    def _do_send(self, message):
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        full_message = f"[鱼苗孵化室报警] {timestamp}\n{message}"

        results = {}

        if self.telegram_token and self.telegram_chat_id:
            results['telegram'] = self._safe_send(
                "Telegram", self._send_telegram, full_message
            )

        if self.wecom_webhook:
            results['wecom'] = self._safe_send(
                "企业微信", self._send_wecom, full_message
            )

        success_count = sum(1 for v in results.values() if v)
        if success_count == 0 and (self.telegram_token or self.wecom_webhook):
            logger.warning("所有报警通道均未配置或发送失败")

        return success_count > 0

    def _safe_send(self, channel_name, send_func, message):
        try:
            send_func(message)
            logger.info(f"{channel_name} 报警发送成功")
            return True
        except Exception as e:
            logger.error(f"{channel_name} 报警发送失败: {e}")
            return False

    def _on_send_complete(self, future):
        try:
            future.result()
        except Exception as e:
            logger.error(f"报警推送异步任务异常: {e}", exc_info=True)

    def _send_telegram(self, message):
        url = f"https://api.telegram.org/bot{self.telegram_token}/sendMessage"
        payload = {
            "chat_id": self.telegram_chat_id,
            "text": message,
            "parse_mode": "HTML"
        }
        response = requests.post(url, json=payload, timeout=10)
        response.raise_for_status()
        result = response.json()
        if not result.get("ok"):
            raise Exception(f"Telegram API error: {result}")

    def _send_wecom(self, message):
        payload = {
            "msgtype": "text",
            "text": {
                "content": message
            }
        }
        response = requests.post(self.wecom_webhook, json=payload, timeout=10)
        response.raise_for_status()
        result = response.json()
        if result.get("errcode") != 0:
            raise Exception(f"企业微信 API error: {result}")

    @classmethod
    def shutdown(cls):
        if cls._executor:
            cls._executor.shutdown(wait=True)
            cls._executor = None
