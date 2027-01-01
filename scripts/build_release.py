"""Unified OwlNoManSky release builder (all 5 cross-platform artifacts)."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import zipfile
from pathlib import Path

_MIN_ZIP_MTIME = 315532800
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from owlnomanssky import display_version  # noqa: E402

DESKTOP_ENTRY = (
    "[Desktop Entry]\n"
    "Type=Application\n"
    "Name=OwlNoManSky\n"
    "GenericName=No Man's Sky Mod Manager\n"
    "Comment=No Man's Sky Mod Manager, MXML Studio, Save Guard & Vulkan Suite\n"
    "Exec=sh -c 'cd \"$(dirname \"$1\")\" && exec ./launch_linux.sh' _ %k\n"
    "Icon=applications-games\n"
    "Terminal=false\n"
    "StartupWMClass=OwlNoManSky\n"
    "Categories=Game;Utility;\n"
)


def read_version() -> str:
    txt = (ROOT / "owlnomanssky" / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', txt)
    if not m:
        raise RuntimeError("Could not read __version__ from owlnomanssky/__init__.py")
    return m.group(1)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def include_file(rel: str) -> bool:
    p = rel.replace("\\", "/")
    if p.startswith(("owlnomanssky/", "presets/", "assets/")):
        return "__pycache__" not in p and not p.endswith((".pyc", ".pyo"))
    return p in (
        "main.py",
        "requirements.txt",
        "README.md",
        "README.pl.md",
        "LICENSE",
        "CHANGELOG.md",
        "SECURITY.md",
        "launch_linux.sh",
        "launch_owlnomanssky.bat",
    )


def build_source_zip(out_dir: Path, ver: str) -> Path:
    zp = out_dir / f"OwlNoManSky-{ver}.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as zf:
        for f in sorted(ROOT.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(ROOT).as_posix()
            if not include_file(rel):
                continue
            data = f.read_bytes()
            if rel.endswith(".sh"):
                data = data.replace(b"\r\n", b"\n")
            info = zipfile.ZipInfo(
                f"OwlNoManSky-{ver}/{rel}",
                date_time=time.gmtime(max(int(f.stat().st_mtime), _MIN_ZIP_MTIME))[:6],
            )
            info.external_attr = (0o755 if rel.endswith(".sh") else 0o644) << 16
            zf.writestr(info, data)
    return zp


def build_linux_tarball(out_dir: Path, ver: str) -> Path:
    tgz = out_dir / f"OwlNoManSky-{ver}-linux.tar.gz"
    with tarfile.open(tgz, "w:gz") as tf:
        for f in sorted(ROOT.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(ROOT).as_posix()
            if not include_file(rel) or rel.endswith(".bat"):
                continue
            data = f.read_bytes()
            if rel.endswith(".sh"):
                data = data.replace(b"\r\n", b"\n")
            info = tarfile.TarInfo(name=f"OwlNoManSky-{ver}/{rel}")
            info.size = len(data)
            info.mode = 0o755 if rel == "launch_linux.sh" else 0o644
            info.mtime = max(int(f.stat().st_mtime), _MIN_ZIP_MTIME)
            tf.addfile(info, io.BytesIO(data))
        db = DESKTOP_ENTRY.encode("utf-8")
        di = tarfile.TarInfo(name=f"OwlNoManSky-{ver}/OwlNoManSky.desktop")
        di.size = len(db)
        di.mode = 0o755
        di.mtime = int(time.time())
        tf.addfile(di, io.BytesIO(db))
    return tgz


def build_linux_run(out_dir: Path, ver: str, lin_tgz: Path) -> Path:
    stub = (ROOT / "scripts" / "linux_sfx_stub.sh").read_text(encoding="utf-8").replace("\r\n", "\n")
    rendered = stub.replace("__APP_VERSION_NAME__", display_version(ver)).replace("__PAYLOAD_SHA256__", sha256_file(lin_tgz))
    if not rendered.endswith("\n"):
        rendered += "\n"
    run_path = out_dir / f"OwlNoManSky-{ver}-linux.run"
    with run_path.open("wb") as out_fh:
        out_fh.write(rendered.encode("utf-8"))
        with lin_tgz.open("rb") as in_fh:
            shutil.copyfileobj(in_fh, out_fh, length=1024 * 1024)
    os.chmod(run_path, 0o755)
    return run_path


def build_windows_zip(out_dir: Path, ver: str) -> tuple[Path, Path]:
    pyi_cmd = [shutil.which("pyinstaller")] if shutil.which("pyinstaller") else [sys.executable, "-m", "PyInstaller"]
    pyi_root = out_dir / f"pyi_build_{ver.replace('.', '')}"
    if pyi_root.exists():
        shutil.rmtree(pyi_root)
    dist_dir = pyi_root / "dist"
    cmd = [
        *pyi_cmd,
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name", "OwlNoManSky",
        "--icon", str(ROOT / "assets" / "owlnomanssky.ico"),
        "--distpath", str(dist_dir),
        "--workpath", str(pyi_root / "work"),
        "--specpath", str(pyi_root),
        "--exclude-module", "tkinter",
        "--exclude-module", "_tkinter",
        "--add-data", f"{ROOT / 'presets'};presets",
        "--add-data", f"{ROOT / 'assets'};assets",
        "--add-data", f"{ROOT / 'owlnomanssky' / 'locale'};owlnomanssky/locale",
        str(ROOT / "main.py"),
    ]
    subprocess.run(cmd, check=True)
    app_dir = dist_dir / "OwlNoManSky"
    win_zip = out_dir / f"OwlNoManSky-{ver}-windows-x64.zip"
    with zipfile.ZipFile(win_zip, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as zf:
        for f in sorted(app_dir.rglob("*")):
            if f.is_file():
                zf.write(f, f"OwlNoManSky/{f.relative_to(app_dir).as_posix()}")
    return win_zip, app_dir


def _find_iscc() -> Path:
    for cand in (
        shutil.which("ISCC"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Inno Setup 6", "ISCC.exe"),
        r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        r"C:\Program Files\Inno Setup 6\ISCC.exe",
    ):
        if cand and Path(cand).is_file():
            return Path(cand)
    raise FileNotFoundError("ISCC.exe (Inno Setup 6) not found.")


def build_windows_installer(out_dir: Path, ver: str, app_dir: Path) -> Path:
    iscc = _find_iscc()
    parts = [p for p in re.split(r"[^0-9]+", ver) if p][:4]
    while len(parts) < 4:
        parts.append("0")
    asm_ver = ".".join(parts)
    cmd = [
        str(iscc), "/Q",
        f"/DMyAppVersion={ver}",
        f"/DMyAppVersionName={display_version(ver)}",
        f"/DMyAsmVersion={asm_ver}",
        f"/DMySourceDir={app_dir}",
        f"/DMyOutDir={out_dir}",
        f"/DMyIconPath={ROOT / 'assets' / 'owlnomanssky.ico'}",
        str(ROOT / "scripts" / "owlnomanssky.iss"),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"ISCC failed:\n{res.stdout}\n{res.stderr}")
    return out_dir / f"OwlNoManSky-{ver}-windows-installer.exe"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=ROOT / "dist_release")
    ap.add_argument("--skip-windows", action="store_true")
    args = ap.parse_args()

    ver = read_version()
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    src_zip = build_source_zip(out_dir, ver)
    lin_tgz = build_linux_tarball(out_dir, ver)
    lin_run = build_linux_run(out_dir, ver, lin_tgz)
    artifacts: list[tuple[str, Path]] = [
        ("linux_run", lin_run),
        ("linux", lin_tgz),
        ("source", src_zip),
    ]
    if not args.skip_windows:
        win_zip, app_dir = build_windows_zip(out_dir, ver)
        win_inst = build_windows_installer(out_dir, ver, app_dir)
        artifacts = [("windows_sfx", win_inst), ("windows", win_zip), *artifacts]

    manifest: dict[str, object] = {"version": ver, "name": display_version(ver), "artifacts": {}}
    sums: list[str] = []
    for key, path in artifacts:
        sha = sha256_file(path)
        manifest["artifacts"][key] = {  # type: ignore[index]
            "filename": path.name,
            "size_bytes": path.stat().st_size,
            "sha256": sha,
        }
        sums.append(f"{sha}  {path.name}")
        print(f"ARTIFACT {key:11s} {path.name} size={path.stat().st_size} sha256={sha}")

    (out_dir / "release_checksums.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (out_dir / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
