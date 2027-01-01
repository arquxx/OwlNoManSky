"""No Man's Sky Photo Mode & Steam F12 screenshot gallery scanner with cached thumbnails."""

from __future__ import annotations

import hashlib
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from .config import discover_steam_libraries
from .linux_vulkan import STEAM_APP_ID, proton_screenshots_dir
from .paths import get_pictures_dir

IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp"})


@dataclass(frozen=True)
class PhotoEntry:
    path: Path
    name: str
    folder: str
    size_bytes: int
    mtime: float


def discover_photo_dirs(game_dir: Path | None = None) -> list[Path]:
    candidates: list[Path] = [get_pictures_dir() / "No Man's Sky"]
    if sys.platform == "win32":
        for env_name in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
            od = os.getenv(env_name, "").strip()
            if od:
                candidates.append(Path(od) / "Pictures" / "No Man's Sky")
        candidates.append(Path.home() / "Pictures" / "No Man's Sky")

    # Steam F12 screenshots
    for lib_root, _ in discover_steam_libraries():
        ud = lib_root / "userdata"
        if ud.is_dir():
            try:
                for user_dir in ud.iterdir():
                    if user_dir.is_dir():
                        candidates.append(user_dir / "760" / "remote" / STEAM_APP_ID / "screenshots")
            except OSError:
                pass

    if game_dir is not None:
        ps = proton_screenshots_dir(game_dir)
        if ps is not None:
            candidates.append(ps)

    found: list[Path] = []
    seen: set[str] = set()
    for base in candidates:
        if not base.is_dir():
            continue
        key = os.path.normcase(os.path.normpath(str(base)))
        if key not in seen:
            seen.add(key)
            found.append(base)
    return found


def scan_gallery_photos(dirs: list[Path]) -> list[PhotoEntry]:
    entries: list[PhotoEntry] = []
    seen: set[str] = set()
    for d in dirs:
        if not d.is_dir():
            continue
        try:
            files = sorted(d.rglob("*"))
        except OSError:
            continue
        for f in files:
            if not f.is_file() or f.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            if f.parent.name.lower() == "thumbnails":
                continue
            key = os.path.normcase(os.path.normpath(str(f)))
            if key in seen:
                continue
            seen.add(key)
            try:
                st = f.stat()
            except OSError:
                continue
            entries.append(PhotoEntry(path=f, name=f.name, folder=f.parent.name, size_bytes=st.st_size, mtime=st.st_mtime))
    entries.sort(key=lambda e: e.mtime, reverse=True)
    return entries


def get_or_create_thumbnail(photo: PhotoEntry, cache_dir: Path, max_size: tuple[int, int] = (320, 180)) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(
        f"{photo.path}|{photo.mtime}|{photo.size_bytes}|{max_size[0]}x{max_size[1]}".encode("utf-8")
    ).hexdigest()[:24]
    thumb_path = cache_dir / f"{digest}.jpg"
    if thumb_path.is_file():
        return thumb_path

    from PIL import Image, ImageOps

    with Image.open(photo.path) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail(max_size, Image.Resampling.LANCZOS)
        tmp = thumb_path.with_suffix(".jpg.tmp")
        img.save(tmp, format="JPEG", quality=84, optimize=True)
        os.replace(tmp, thumb_path)
    return thumb_path
