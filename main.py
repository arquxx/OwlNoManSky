"""Entry point for OwlNoManSky (PyQt6 desktop manager for No Man's Sky)."""

from __future__ import annotations

import sys
import threading
import traceback
from pathlib import Path


def _show_fatal(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(0, msg, "OwlNoManSky Error", 0x10)
        except Exception:
            pass


def _install_qt_message_handler() -> None:
    try:
        from PyQt6.QtCore import QtMsgType, qInstallMessageHandler
        from owlnomanssky.logger import emit

        def _qt_handler(msg_type, _ctx, message: str) -> None:
            txt = (message or "").strip()
            if not txt:
                return
            if msg_type in (QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
                emit("ERROR", f"[Qt] {txt}")
            elif msg_type == QtMsgType.QtWarningMsg:
                emit("WARN", f"[Qt] {txt}")
            else:
                emit("DEBUG", f"[Qt] {txt}")

        qInstallMessageHandler(_qt_handler)
    except Exception:
        pass


def _show_error_window(context: str, exc: BaseException) -> bool:
    try:
        from PyQt6.QtWidgets import QApplication

        if QApplication.instance() is None:
            return False
        from owlnomanssky.error_window import report_unexpected

        report_unexpected(context, exc)
        return True
    except Exception:
        return False


def _install_global_exception_hooks() -> None:
    def _log_crash(kind: str, exc_type, exc_value, exc_tb) -> str:
        tb_text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        try:
            from owlnomanssky.logger import emit_exception

            emit_exception(f"Unhandled {kind}", exc_value)
        except Exception:
            pass
        print(f"[OwlNoManSky] Unhandled {kind}:\n{tb_text}", file=sys.stderr, flush=True)
        return tb_text

    def _sys_hook(exc_type, exc_value, exc_tb) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        tb_text = _log_crash("exception", exc_type, exc_value, exc_tb)
        if _show_error_window("Unhandled exception", exc_value):
            return
        _show_fatal(f"{exc_type.__name__}: {exc_value}\n\n{tb_text[-700:]}")

    def _thread_hook(args: threading.ExceptHookArgs) -> None:
        if args.exc_type is SystemExit:
            return
        kind = f"thread exception ({args.thread.name if args.thread else 'worker'})"
        _log_crash(kind, args.exc_type, args.exc_value, args.exc_traceback)
        if args.exc_value is not None:
            _show_error_window(f"Unhandled {kind}", args.exc_value)

    sys.excepthook = _sys_hook
    threading.excepthook = _thread_hook


def _preflight_runtime_env() -> None:
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        if not (exe_dir / "_internal").is_dir():
            _show_fatal(
                "OwlNoManSky was launched without its '_internal' folder.\n\n"
                "Extract the entire ZIP archive to a normal folder first, then run OwlNoManSky.exe."
            )
            sys.exit(1)
    try:
        from owlnomanssky.paths import ensure_process_temp_dir

        ensure_process_temp_dir()
    except Exception as exc:
        _show_fatal(f"Temporary folder check failed:\n{exc}")
        sys.exit(1)


def main() -> None:
    _preflight_runtime_env()
    _install_global_exception_hooks()
    try:
        import PyQt6  # noqa: F401
        import PIL  # noqa: F401
    except ImportError as exc:
        root = Path(__file__).resolve().parent
        hint = "launch_owlnomanssky.bat" if sys.platform == "win32" else "./launch_linux.sh"
        _show_fatal(
            f"Missing dependency: {exc}\n\n"
            f"Start OwlNoManSky using {hint} or run:\n"
            f"pip install -r \"{root / 'requirements.txt'}\""
        )
        sys.exit(1)

    _install_qt_message_handler()
    try:
        from owlnomanssky.startup import run_app

        run_app()
    except Exception as exc:
        try:
            from owlnomanssky.logger import emit_exception

            emit_exception("Fatal startup error", exc)
        except Exception:
            pass
        try:
            from owlnomanssky.error_window import show_fatal_error

            show_fatal_error(exc)
        except Exception:
            _show_fatal(f"OwlNoManSky failed to start:\n\n{traceback.format_exc()}")
        sys.exit(1)


if __name__ == "__main__":
    main()
