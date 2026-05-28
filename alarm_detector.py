import logging
import time

import config

logger = logging.getLogger(__name__)


class AlarmDetector:
    def __init__(self, db, fluctuation_window=None, fluctuation_threshold=None,
                 max_offline_seconds=None, alarm_cooldown=None,
                 target_temperature=None, heater_fault_duration=None,
                 heater_stuck_temp_delta=None):
        self.db = db
        self.fluctuation_window = fluctuation_window or config.FLUCTUATION_WINDOW
        self.fluctuation_threshold = fluctuation_threshold or config.FLUCTUATION_THRESHOLD
        self.max_offline_seconds = max_offline_seconds or config.MAX_OFFLINE_SECONDS
        self.alarm_cooldown = alarm_cooldown or config.ALARM_COOLDOWN
        self.target_temperature = target_temperature or config.TARGET_TEMPERATURE
        self.heater_fault_duration = heater_fault_duration or config.HEATER_FAULT_DURATION
        self.heater_stuck_temp_delta = heater_stuck_temp_delta or config.HEATER_STUCK_TEMP_DELTA

    def check_fluctuation(self):
        readings = self.db.get_recent_readings(self.fluctuation_window)
        valid_temps = [r['temperature'] for r in readings if r['success'] == 1]

        if len(valid_temps) < 2:
            return False, None

        temp_min = min(valid_temps)
        temp_max = max(valid_temps)
        fluctuation = temp_max - temp_min

        if fluctuation >= self.fluctuation_threshold:
            message = (f"⚠️ 温度突变报警！5分钟内波动 {fluctuation:.2f}°C "
                       f"(最低 {temp_min:.2f}°C, 最高 {temp_max:.2f}°C)")
            logger.warning(message)
            return True, message

        return False, None

    def check_offline(self):
        last_reading = self.db.get_last_successful_reading()

        if last_reading is None:
            message = "⚠️ 设备断线报警！从未成功读取过温度数据"
            logger.warning(message)
            return True, message

        offline_seconds = int(time.time()) - last_reading['timestamp']

        if offline_seconds >= self.max_offline_seconds:
            message = (f"⚠️ 设备断线报警！已 {offline_seconds} 秒未读取到数据 "
                       f"(最后温度: {last_reading['temperature']:.2f}°C)")
            logger.warning(message)
            return True, message

        return False, None

    def check_heater_fault(self):
        readings = self.db.get_heater_active_readings(self.heater_fault_duration)

        if len(readings) < 5:
            return False, None

        heater_active_count = sum(1 for r in readings if r['heater_status'] == 1)
        heater_active_ratio = heater_active_count / len(readings)

        if heater_active_ratio < 0.8:
            return False, None

        valid_temps = [r['temperature'] for r in readings]
        temp_min = min(valid_temps)
        temp_max = max(valid_temps)
        temp_variation = temp_max - temp_min

        if temp_variation > self.heater_stuck_temp_delta:
            return False, None

        avg_temp = sum(valid_temps) / len(valid_temps)
        if avg_temp >= self.target_temperature:
            return False, None

        time_span = readings[-1]['timestamp'] - readings[0]['timestamp']
        hours = time_span / 3600

        message = (
            f"🔥 加热故障预警！加热棒持续工作 {hours:.1f} 小时，"
            f"但水温始终徘徊在 {avg_temp:.2f}°C 左右，"
            f"未达到设定温度 {self.target_temperature}°C。"
            f"请检查加热棒是否损坏或加热功率不足！"
            f"(温度波动: {temp_variation:.2f}°C)"
        )
        logger.warning(message)
        return True, message

    def check_all(self):
        alarms = []

        offline, offline_msg = self.check_offline()
        if offline and self._should_send_alarm('offline'):
            alarms.append(('offline', offline_msg))

        if not offline:
            fluctuation, fluct_msg = self.check_fluctuation()
            if fluctuation and self._should_send_alarm('fluctuation'):
                alarms.append(('fluctuation', fluct_msg))

            heater_fault, heater_msg = self.check_heater_fault()
            if heater_fault and self._should_send_alarm('heater_fault'):
                alarms.append(('heater_fault', heater_msg))

        return alarms

    def _should_send_alarm(self, alarm_type):
        last_time = self.db.get_last_alarm_time(alarm_type)
        if last_time is None:
            return True
        return (int(time.time()) - last_time) >= self.alarm_cooldown
