import logging
import time
import requests
from requests.exceptions import RequestException

import config

logger = logging.getLogger(__name__)


class TemperatureReader:
    MAX_RETRIES = 3
    RETRY_BACKOFF = 2

    def __init__(self, api_url=None, timeout=None):
        self.api_url = api_url or config.TEMPERATURE_API_URL
        self.timeout = timeout or config.HTTP_TIMEOUT

    def read(self):
        last_error = None

        for attempt in range(1, self.MAX_RETRIES + 1):
            try:
                temperature, heater_status = self._read_once()
                if attempt > 1:
                    logger.info(
                        f"第 {attempt} 次重试成功读取温度: {temperature}°C, "
                        f"加热棒状态: {'工作中' if heater_status else '关闭'}"
                    )
                else:
                    logger.info(
                        f"成功读取温度: {temperature}°C, "
                        f"加热棒状态: {'工作中' if heater_status else '关闭'}"
                    )
                return temperature, True, None, heater_status
            except (RequestException, ValueError, KeyError) as e:
                last_error = str(e)
                if attempt < self.MAX_RETRIES:
                    wait = self.RETRY_BACKOFF ** attempt
                    logger.warning(
                        f"第 {attempt} 次读取失败({last_error}), "
                        f"{wait}s 后重试..."
                    )
                    time.sleep(wait)
                else:
                    logger.error(
                        f"连续 {self.MAX_RETRIES} 次读取失败, 最后错误: {last_error}"
                    )

        error_msg = f"读取温度失败(已重试{self.MAX_RETRIES}次): {last_error}"
        return None, False, error_msg, 0

    def _read_once(self):
        response = requests.get(self.api_url, timeout=self.timeout)
        response.raise_for_status()
        data = response.json()
        temperature = self._parse_temperature(data)
        heater_status = self._parse_heater_status(data)
        return temperature, heater_status

    def _parse_heater_status(self, data):
        if isinstance(data, dict):
            for key in ['heater_status', 'heater', 'heater_on', 'heating',
                        'relay_status', 'status', 'heater_state']:
                if key in data:
                    val = data[key]
                    if isinstance(val, bool):
                        return 1 if val else 0
                    if isinstance(val, (int, float)):
                        return 1 if val != 0 else 0
                    if isinstance(val, str):
                        if val.lower() in ('1', 'true', 'on', 'yes', 'working', 'active'):
                            return 1
                        if val.lower() in ('0', 'false', 'off', 'no', 'idle', 'inactive'):
                            return 0

            for val in data.values():
                if isinstance(val, dict):
                    try:
                        return self._parse_heater_status(val)
                    except ValueError:
                        continue

        return 0

    def _parse_temperature(self, data, depth=0):
        if depth > 3:
            raise ValueError(f"无法从数据中解析温度: {data}")

        if isinstance(data, dict):
            for key in ['temperature', 'temp', 'water_temp', 'value', 't']:
                if key in data:
                    val = data[key]
                    if isinstance(val, (int, float)):
                        return float(val)
                    if isinstance(val, str):
                        try:
                            return float(val)
                        except ValueError:
                            pass
            for val in data.values():
                if isinstance(val, (dict, list)):
                    try:
                        return self._parse_temperature(val, depth + 1)
                    except ValueError:
                        continue

        if isinstance(data, list) and len(data) > 0:
            for item in data:
                try:
                    return self._parse_temperature(item, depth + 1)
                except ValueError:
                    continue

        if isinstance(data, (int, float)):
            return float(data)
        if isinstance(data, str):
            try:
                return float(data)
            except ValueError:
                pass

        raise ValueError(f"无法从数据中解析温度: {data}")
