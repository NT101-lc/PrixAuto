"""Dòng lệnh: chạy tất cả tài khoản không mở giao diện (dùng cho Task Scheduler), chỉ kiểm tra (--check),
chọn việc cho một lần chạy (--all / --only / --skip), xem và sửa cài đặt (--settings / --set)."""

import random
import threading
import time

from .core import security
from .core.config import DATA_DIR, HISTORY_FILE, load_settings, save_settings
from .core.runner import Runner
from .core.schema import EVERYTHING, SETTING_SCHEMA, TASKS, parse_setting
from .search.bank import QueryBank

# cài đặt nội bộ của giao diện, không in ra ở --settings
_HIDDEN = {"onboarded", "risk_ack"}


def parse_tasks(text: str) -> list:
    """'pc,mobile' -> ["pc", "mobile"]. Tên lạ thì raise ValueError kèm danh sách tên hợp lệ."""
    names = [t.strip().lower() for t in (text or "").split(",") if t.strip()]
    bad = [t for t in names if t not in TASKS]
    if bad or not names:
        raise ValueError(f"Việc không hợp lệ: {', '.join(bad) or '(trống)'}. Chọn trong: {', '.join(TASKS)}")
    return names


def apply_flags(settings: dict, headless: bool = False, all_tasks: bool = False, only=(), skip=()) -> dict:
    """Cờ dòng lệnh ghi đè Cài đặt cho lần chạy này (không lưu lại).

    --headless chạy ẩn; --all bật mọi việc (như nút "Làm tất cả"); --only chỉ làm các việc liệt kê;
    --skip bỏ các việc liệt kê (áp dụng sau cùng, nên --all --skip browse = mọi việc trừ lướt web)."""
    if headless:
        settings["headless"] = True
    if all_tasks:
        settings.update(EVERYTHING)
    if only:
        for key in TASKS.values():
            settings[key] = False
        for t in only:
            settings[TASKS[t]] = True
    for t in skip:
        settings[TASKS[t]] = False
    return settings


def _fmt(value) -> str:
    return ("on" if value else "off") if isinstance(value, bool) else str(value)


def show_settings(settings: dict = None, out=print) -> None:
    """In các việc (tên dùng cho --only / --skip) rồi các cài đặt khác (tên dùng cho --set)."""
    s = settings if settings is not None else load_settings()
    out("Việc trong một lượt chạy (tên bên trái dùng cho --only / --skip / --set, vd --set browse=off):")
    for name, key in TASKS.items():
        out(f"  {name:<8} {_fmt(s.get(key)):<4} ({key})")
    out("Cài đặt khác (đổi bằng --set key=value):")
    for key, rule in SETTING_SCHEMA.items():
        if key in TASKS.values() or key in _HIDDEN:
            continue
        kind, *lim = rule
        hint = "on/off" if kind is bool else f"{lim[0]}-{lim[1]}" if kind is int else \
            " / ".join(repr(v) for v in lim[0]) if isinstance(lim[0], tuple) else "text"
        out(f"  {key:<24} {_fmt(s.get(key)):<10} [{hint}]")


def set_settings(pairs: list, out=print) -> dict:
    """Lưu các 'key=value' vào cài đặt (kiểm tra như giao diện). Một giá trị sai thì không lưu gì cả."""
    changes = dict(parse_setting(p) for p in pairs)  # ValueError nếu có giá trị sai
    s = load_settings()
    s.update(changes)
    if s["search_delay_max"] < s["search_delay_min"]:  # giống giao diện: max không nhỏ hơn min
        s["search_delay_max"] = s["search_delay_min"]
    save_settings(s)
    for key, value in changes.items():
        out(f"Đã lưu {key} = {_fmt(value)}")
    return s


def start_jitter(max_minutes=None, sleep=time.sleep, rnd=random) -> float:
    """Lịch tự chạy: chờ ngẫu nhiên 0..max_minutes phút trước khi bắt đầu, để ngày nào cũng không chạy đúng một giờ.

    Gọi trước khi giữ khóa chạy 1 bản, nên trong lúc chờ vẫn mở được giao diện. Trả số giây đã chờ."""
    if max_minutes is None:
        max_minutes = load_settings().get("start_jitter_max", 30)
    try:
        max_minutes = max(0, min(120, int(max_minutes)))
    except (TypeError, ValueError):
        return 0.0
    if not max_minutes:
        return 0.0
    wait = rnd.uniform(0, max_minutes * 60)
    print(f"[{time.strftime('%H:%M:%S')}] Chờ ngẫu nhiên {wait / 60:.1f} phút trước khi chạy "
          f"(đổi trong Cài đặt, hoặc thêm --now để chạy ngay)", flush=True)
    sleep(wait)
    return wait


def run_cli(headless: bool, action: str = "run", all_tasks: bool = False, only=(), skip=()) -> None:
    security.harden_data_dir(DATA_DIR)
    settings = apply_flags(load_settings(), headless, all_tasks, only, skip)
    if action == "run":
        on = [name for name, key in TASKS.items() if settings.get(key)]
        print(f"[{time.strftime('%H:%M:%S')}] Việc sẽ làm: {', '.join(on) or '(không có việc nào)'}", flush=True)
    if not settings["profiles"]:
        print("Chưa có tài khoản nào. Mở giao diện (python -m rewards_bot) để thêm tài khoản.")
        return
    bank = QueryBank(HISTORY_FILE, int(settings.get("history_days", 30)))
    finished = threading.Event()
    left = {p["name"] for p in settings["profiles"]}
    lock = threading.Lock()

    def done(name):
        with lock:
            left.discard(name)
            if not left:
                finished.set()

    def status(name, data):
        for item in data.get("check") or []:  # kết quả --check
            mark = {"ok": "OK  ", "warn": "WARN", "fail": "FAIL"}[item["level"]]
            print(f"  [{name}] {mark} {item['title']}: {item['detail']}", flush=True)

    runner = Runner(bank,
                    log=lambda n, m: print(f"[{time.strftime('%H:%M:%S')}] [{n}] {m}", flush=True),
                    status=status, done=done)
    runner.start(settings["profiles"], settings, action=action)
    try:
        while not finished.wait(1):
            pass
    except KeyboardInterrupt:
        runner.stop()
        runner.wait(30)
