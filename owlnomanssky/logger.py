"""Structured rotating file logger + UI callback fanout + startup diagnostics for OwlNoManSky."""

from __future__ import annotations

import collections
import datetime as _dt
import inspect
import logging
import os
import platform
import sys
import threading
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Callable

from .paths import get_log_dir, get_safe_temp_root

LOG_DIR = get_log_dir()
LOG_FILE = LOG_DIR / "owlnomanssky.log"

_LOCK = threading.RLock()
_UI_CALLBACK: Callable[[str, str], None] | None = None
_LOGGER: logging.Logger | None = None
_RECENT_UI_LINES: collections.deque[tuple[str, str]] = collections.deque(maxlen=500)


def _caller_tag() -> str:
    try:
        frame = inspect.currentframe()
        if frame is None:
            return ""
        f = frame.f_back
        while f is not None:
            fname = f.f_code.co_filename
            if not fname.endswith("logger.py"):
                return f"{Path(fname).stem}:{f.f_lineno}"
            f = f.f_back
    except Exception:
        pass
    return ""


def get_logger() -> logging.Logger:
    global _LOGGER, LOG_DIR, LOG_FILE
    with _LOCK:
        if _LOGGER is not None:
            return _LOGGER
        logger = logging.getLogger("owlnomanssky")
        logger.setLevel(logging.DEBUG)
        if not logger.handlers:
            handler: logging.Handler | None = None
            for cand_dir in (LOG_DIR, None):
                try:
                    target_dir = cand_dir if cand_dir is not None else (get_safe_temp_root() / "logs")
                    target_dir.mkdir(parents=True, exist_ok=True)
                    target_file = target_dir / "owlnomanssky.log"
                    handler = RotatingFileHandler(
                        target_file,
                        maxBytes=5 * 1024 * 1024,
                        backupCount=4,
                        encoding="utf-8",
                    )
                    LOG_DIR = target_dir
                    LOG_FILE = target_file
                    break
                except Exception:
                    continue
            if handler is None:
                handler = logging.StreamHandler(sys.stderr)
            handler.setFormatter(
                logging.Formatter("%(asctime)s.%(msecs)03d [%(levelname)-5s] [%(threadName)s] %(message)s", "%Y-%m-%d %H:%M:%S")
            )
            logger.addHandler(handler)
        _LOGGER = logger
        return logger


def get_recent_log_lines() -> list[tuple[str, str]]:
    with _LOCK:
        return list(_RECENT_UI_LINES)


def set_ui_sink(cb: Callable[[str, str], None] | None, *, replay: bool = True) -> None:
    global _UI_CALLBACK
    with _LOCK:
        _UI_CALLBACK = cb
        buffered = list(_RECENT_UI_LINES) if (cb is not None and replay) else []
    if cb is not None and buffered:
        for lvl, line in buffered:
            try:
                cb(lvl, line)
            except Exception:
                break


def emit(level: str, message: str) -> None:
    lvl = level.upper()
    if lvl not in ("INFO", "OK", "WARN", "ERROR", "DEBUG"):
        lvl = "INFO"
    tag = _caller_tag()
    file_msg = f"[{tag}] {message}" if tag else message
    logger = get_logger()
    py_level = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "OK": logging.INFO,
        "WARN": logging.WARNING,
        "ERROR": logging.ERROR,
    }[lvl]
    try:
        logger.log(py_level, file_msg)
    except Exception:
        pass

    stamp = _dt.datetime.now().strftime("%H:%M:%S")
    ui_line = f"[{stamp}] [{lvl:<5}]" + (f" [{tag}] " if tag else " ") + message
    with _LOCK:
        _RECENT_UI_LINES.append((lvl, ui_line))
        cb = _UI_CALLBACK
    if cb is not None:
        try:
            cb(lvl, ui_line)
        except Exception:
            pass


def _extract_app_frame(exc: BaseException) -> str:
    tb = exc.__traceback__
    if tb is None:
        return ""
    frames = traceback.extract_tb(tb)
    app_frames = [fr for fr in frames if "owlnomanssky" in fr.filename.replace("\\", "/") or fr.filename.endswith("main.py")]
    target = app_frames[-1] if app_frames else (frames[-1] if frames else None)
    if target is None:
        return ""
    return f"{Path(target.filename).name}:{target.lineno} in {target.name}()"


def emit_exception(context: str, exc: BaseException) -> None:
    tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    where = _extract_app_frame(exc)
    loc_sfx = f" @ {where}" if where else ""
    try:
        get_logger().error("%s%s: %s: %s\n%s", context, loc_sfx, type(exc).__name__, exc, tb)
    except Exception:
        pass
    emit("ERROR", f"{context} ({type(exc).__name__}{loc_sfx}): {exc}")


def log_startup_diagnostics(cfg: Any, *, version: str = "") -> None:
    try:
        safe_tmp = get_safe_temp_root()
    except Exception as exc:
        safe_tmp = f"<UNAVAILABLE: {exc}>"
    game_dir = Path(getattr(cfg, "game_dir", "") or "")
    has_exe = game_dir.is_dir() and (game_dir / "Binaries" / "NMS.exe").is_file()
    emit(
        "INFO",
        f"=== Session Diagnostics | OwlNoManSky v{version} | OS={platform.system()} {platform.release()} ({platform.machine()}) "
        f"| Python={sys.version.split()[0]} | frozen={bool(getattr(sys, 'frozen', False))} ===",
    )
    emit(
        "DEBUG",
        f"Paths | exe={sys.executable} | temp_env={os.environ.get('TEMP', '')!r} | safe_tmp={safe_tmp} | log={LOG_FILE}",
    )
    emit(
        "INFO",
        f"Config | edition={getattr(cfg, 'game_edition', '?')} | game_dir={game_dir} (NMS.exe={'OK' if has_exe else 'MISSING'}) "
        f"| downloads={getattr(cfg, 'downloads_dir', '')} | api_key={'SET' if getattr(cfg, 'effective_api_key', lambda: '')() else 'NONE'}",
    )
