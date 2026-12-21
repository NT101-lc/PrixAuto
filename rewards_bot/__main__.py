"""
PrixAuto

    python -m rewards_bot                        # mở giao diện
    python -m rewards_bot --run-all [--headless] # chạy tất cả tài khoản không cần giao diện, làm các việc đang bật
        --all                                    # ... làm mọi việc (như nút "Làm tất cả"), bỏ qua công tắc trong Cài đặt
        --only pc,mobile                         # ... chỉ làm các việc này
        --skip browse,visual                     # ... bỏ các việc này (dùng chung được với --all)
    python -m rewards_bot --check                # kiểm tra (chẩn đoán) tất cả tài khoản, không search
    python -m rewards_bot --checkin              # chỉ check-in app điện thoại cho tất cả tài khoản (giữ chuỗi)
    python -m rewards_bot --settings             # xem cài đặt và tên các việc
    python -m rewards_bot --set do_browse=off --set max_parallel=2   # sửa và lưu cài đặt, không cần mở app
    (--run-all / --checkin chờ ngẫu nhiên 0..start_jitter_max phút trước khi chạy; thêm --now để chạy ngay)
    --all / --only / --skip chỉ áp dụng cho lần chạy đó; muốn đổi hẳn thì dùng --set.
"""

import argparse
import os
import sys

from . import APP_NAME
from .core.instance import AlreadyRunning, single_instance
from .core.schema import TASKS


def _safe_console() -> None:
    """In tiếng Việt ra console Windows (cp1252) không làm app chết. Bản .exe không có console: PyInstaller để stdout là
    None hoặc một luồng giả mã cp1252 không đổi được, nên thay bằng luồng rỗng UTF-8."""
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name)
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))


def main() -> None:
    _safe_console()
    tasks = ", ".join(TASKS)
    ap = argparse.ArgumentParser(prog="rewards_bot")
    ap.add_argument("--run-all", action="store_true", help="chạy tất cả tài khoản không mở giao diện")
    ap.add_argument("--check", action="store_true", help="kiểm tra tất cả tài khoản (không search)")
    ap.add_argument("--checkin", action="store_true",
                    help="chỉ check-in app điện thoại cho tất cả tài khoản (lịch riêng để giữ chuỗi)")
    ap.add_argument("--headless", action="store_true", help="chạy ẩn trình duyệt")
    ap.add_argument("--all", dest="all_tasks", action="store_true",
                    help="--run-all làm mọi việc, bỏ qua công tắc trong Cài đặt (không lưu)")
    ap.add_argument("--only", metavar="VIỆC", help=f"--run-all chỉ làm các việc này, cách nhau dấu phẩy: {tasks}")
    ap.add_argument("--skip", metavar="VIỆC", help="--run-all bỏ các việc này, cách nhau dấu phẩy (như --only)")
    ap.add_argument("--settings", action="store_true", help="in cài đặt hiện tại và tên các việc")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help="sửa và lưu một cài đặt (lặp lại được), ví dụ --set do_browse=off; xem tên bằng --settings")
    ap.add_argument("--now", action="store_true",
                    help="--run-all / --checkin chạy ngay, không chờ ngẫu nhiên trước khi bắt đầu")
    args = ap.parse_args()
    from .cli import parse_tasks
    from .core.schema import parse_setting
    try:  # kiểm tra trước khi chờ ngẫu nhiên, để gõ sai là báo ngay
        only = parse_tasks(args.only) if args.only else []
        skip = parse_tasks(args.skip) if args.skip else []
        for pair in args.set:
            parse_setting(pair)
    except ValueError as e:
        ap.error(str(e))
    if (args.all_tasks or only or skip) and not args.run_all:
        ap.error("--all / --only / --skip chỉ dùng cùng --run-all")
    if args.all_tasks and only:
        ap.error("chọn --all hoặc --only, không dùng cả hai")
    if args.settings and not args.set:
        from .cli import show_settings
        show_settings()  # chỉ đọc: xem được cả khi app đang mở
        return
    cli_mode = args.run_all or args.check or args.checkin or bool(args.set)
    if (args.run_all or args.checkin) and not args.now:
        from .cli import start_jitter
        try:
            start_jitter()
        except KeyboardInterrupt:
            return
    try:
        with single_instance():  # --set cũng giữ khóa: app đang mở sẽ ghi đè cài đặt khi lưu lần sau
            if args.set:
                from .cli import set_settings, show_settings
                set_settings(args.set)
                if args.settings:
                    show_settings()
                if not (args.run_all or args.check or args.checkin):
                    return
            if args.run_all or args.check or args.checkin:
                from .cli import run_cli
                run_cli(args.headless, action="check" if args.check else "checkin" if args.checkin else "run",
                        all_tasks=args.all_tasks, only=only, skip=skip)
                return
            try:
                from .ui.webapp import main as web_main
            except ImportError as e:
                print(f"Thiếu thư viện giao diện ({e}). Cài bằng: pip install -r requirements.txt")
                sys.exit(1)
            web_main()
    except AlreadyRunning:
        msg = f"{APP_NAME} đang chạy ở cửa sổ khác. Đóng cửa sổ đó trước khi mở lại."
        print(msg)
        if not cli_mode:  # chỉ hiện hộp thoại khi mở giao diện, không chặn lệnh chạy tự động
            try:
                import ctypes
                ctypes.windll.user32.MessageBoxW(None, msg, APP_NAME, 0x40)
            except Exception:
                pass
        sys.exit(1)


if __name__ == "__main__":
    main()
