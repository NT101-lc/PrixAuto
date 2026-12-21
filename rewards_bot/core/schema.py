"""Kiểu và khoảng hợp lệ của từng cài đặt, dùng chung cho giao diện (webapp) và dòng lệnh (cli).

Mọi giá trị từ giao diện hay từ `--set key=value` đều được kiểm tra ở đây trước khi lưu.
"""

import re

from . import notify

SETTING_SCHEMA = {
    "search_delay_min": (int, 1, 600), "search_delay_max": (int, 1, 600), "extra_searches": (int, 0, 20),
    "max_parallel": (int, 1, 10), "history_days": (int, 0, 365),
    "browse_minutes": (int, 1, 240),
    "search_browse": (bool,), "search_click_pct": (int, 0, 100),
    "search_typing": (bool,), "start_jitter_max": (int, 0, 120),
    "stall_after": (int, 3, 30), "visual_max_tries": (int, 1, 10), "log_keep_days": (int, 1, 90),
    "headless": (bool,), "do_quests": (bool,), "do_pc": (bool,), "do_mobile": (bool,), "do_visual": (bool,),
    "do_checkin": (bool,), "do_read_earn": (bool,),
    "do_browse": (bool,), "bypass_proxy": (bool,), "fun_mode": (bool,),
    "browse_auto_stop": (bool,), "do_quest_tasks": (bool,), "custom_searches": (bool,),
    "pc_searches": (int, 0, 50), "mobile_searches": (int, 0, 50),
    "browser_channel": (str, ("msedge", "chrome", "")),
    "theme": (str, ("system", "light", "dark", "cyberpunk")),
    "language": (str, ("vi", "en")),
    "onboarded": (bool,), "check_updates": (bool,),
    "auto_refresh_open": (bool,), "auto_refresh_after_run": (bool,),
    "notify_mode": (str, notify.MODES),
    "telegram_chat_id": (str, re.compile(r"(-?\d{1,20}|@[A-Za-z0-9_]{5,32})?")),
    "risk_ack": (str, re.compile(r"(\d{1,4}\.\d{1,4}\.\d{1,4})?")),  # số phiên bản lúc đồng ý, hoặc rỗng
}
SETTING_KEYS = tuple(SETTING_SCHEMA)

# các việc của một lượt chạy: tên ngắn dùng ở dòng lệnh (--only / --skip) -> công tắc trong cài đặt
TASKS = {
    "daily": "do_quests",         # Daily Set + Keep earning
    "quests": "do_quest_tasks",   # Quests nhiều bước (trang Earn)
    "pc": "do_pc",
    "mobile": "do_mobile",
    "visual": "do_visual",        # Visual Search
    "checkin": "do_checkin",      # check-in app điện thoại
    "read": "do_read_earn",       # Read to Earn
    "browse": "do_browse",        # lướt web tính phút Edge
}
# "Làm tất cả": chạy như "run" nhưng bật mọi việc, bỏ qua các công tắc (không đổi cài đặt đã lưu)
EVERYTHING = {key: True for key in TASKS.values()}

_TRUE = {"1", "true", "on", "yes", "bat", "bật"}
_FALSE = {"0", "false", "off", "no", "tat", "tắt"}


def clean_setting(key, value):
    """Trả về giá trị đã kiểm tra, hoặc raise ValueError."""
    kind, *rule = SETTING_SCHEMA[key]
    if kind is bool:
        if not isinstance(value, bool):
            raise ValueError(f"{key} phải là bật/tắt")
        return value
    if kind is int:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or int(value) != value:
            raise ValueError(f"{key} phải là số nguyên")
        lo, hi = rule
        if not lo <= value <= hi:
            raise ValueError(f"{key} phải trong khoảng {lo}-{hi}")
        return int(value)
    if isinstance(rule[0], re.Pattern):
        if not isinstance(value, str) or not rule[0].fullmatch(value):
            raise ValueError(f"{key} không hợp lệ")
        return value
    if value not in rule[0]:
        raise ValueError(f"{key} không hợp lệ ({' / '.join(repr(v) for v in rule[0])})")
    return value


def parse_setting(text: str) -> tuple:
    """'key=value' gõ ở dòng lệnh -> (key, giá trị đúng kiểu, đã kiểm tra). Sai thì raise ValueError."""
    key, sep, raw = text.partition("=")
    key, raw = key.strip(), raw.strip()
    if not sep or not key:
        raise ValueError(f"'{text}': cần dạng key=value")
    key = TASKS.get(key.lower(), key)  # tên ngắn của việc: browse=off -> do_browse=off
    if key not in SETTING_SCHEMA:
        raise ValueError(f"Không có cài đặt '{key}'. Xem danh sách bằng --settings")
    kind = SETTING_SCHEMA[key][0]
    if kind is bool:
        low = raw.lower()
        if low not in _TRUE | _FALSE:
            raise ValueError(f"{key} phải là on/off")
        return key, low in _TRUE
    if kind is int:
        try:
            return key, clean_setting(key, int(raw))
        except ValueError as e:
            if str(e).startswith(key):
                raise
            raise ValueError(f"{key} phải là số nguyên") from None
    return key, clean_setting(key, raw)
