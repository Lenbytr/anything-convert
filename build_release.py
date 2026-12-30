"""
Empaquetador standalone de Anything Convert para Windows (PyInstaller --onedir -> .zip para Winget).
Genera:
  dist/AnythingConvert/AnythingConvert.exe
  dist/AnythingConvert-<version>-win64.zip
  Imprime el SHA256 del paquete para los manifiestos de Winget.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

VERSION = "1.2.0"
APP_NAME = "AnythingConvert"
PROJECT_DIR = Path(__file__).resolve().parent
DIST_DIR = PROJECT_DIR / "dist"
BUILD_DIR = PROJECT_DIR / "build"
ASSETS_DIR = PROJECT_DIR / "assets"
UI_DIR = PROJECT_DIR / "ui"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def build() -> Path:
    sys.path.insert(0, str(PROJECT_DIR))
    from engine import dump_catalog_js
    from icon_gen import ensure_app_icon
    from version import APP_VERSION

    global VERSION
    VERSION = APP_VERSION

    print("[1/4] Generando ícono y catalog.js...")
    icon_path = ensure_app_icon(ASSETS_DIR)
    dump_catalog_js(UI_DIR / "catalog.js")

    print("[2/4] Limpiando build/ y dist/ anteriores...")
    for d in (BUILD_DIR, DIST_DIR):
        if d.exists():
            shutil.rmtree(d)

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name",
        APP_NAME,
        "--icon",
        str(icon_path),
        "--add-data",
        f"{UI_DIR};ui",
        "--add-data",
        f"{ASSETS_DIR};assets",
        # Colecciones necesarias para WebView2, codecs nativos y binarios de FFmpeg
        "--collect-all",
        "imageio_ffmpeg",
        "--collect-all",
        "webview",
        "--collect-all",
        "pythonnet",
        "--collect-all",
        "clr_loader",
        "--collect-all",
        "pillow_heif",
        "--collect-all",
        "rawpy",
        "--collect-all",
        "imagecodecs",
        "--collect-all",
        "resvg_py",
        "--collect-all",
        "vtracer",
        "--collect-all",
        "psd_tools",
        "--collect-all",
        "OpenEXR",
        "--collect-all",
        "py7zr",
        "--collect-binaries",
        "pymupdf",
        "--hidden-import",
        "engine",
        "--hidden-import",
        "converter",
        "--hidden-import",
        "extra_codecs",
        "--hidden-import",
        "media_codecs",
        "--hidden-import",
        "windows_integration",
        "--hidden-import",
        "icon_gen",
        "--hidden-import",
        "version",
        "--hidden-import",
        "updater",
        "--hidden-import",
        "pipelines",
        "--hidden-import",
        "watcher",
        "--hidden-import",
        "pymupdf4llm",
        "--hidden-import",
        "tifffile",
        "--exclude-module",
        "tkinter",
        "--exclude-module",
        "customtkinter",
        "--exclude-module",
        "tkinterdnd2",
        str(PROJECT_DIR / "app.py"),
    ]

    print("[3/4] Compilando con PyInstaller...")
    subprocess.run(cmd, cwd=str(PROJECT_DIR), check=True)

    app_out_dir = DIST_DIR / APP_NAME
    exe_path = app_out_dir / f"{APP_NAME}.exe"
    if not exe_path.exists():
        raise FileNotFoundError(f"No se encontró el ejecutable esperado: {exe_path}")

    zip_path = DIST_DIR / f"{APP_NAME}-{VERSION}-win64.zip"
    print(f"[4/4] Empaquetando {zip_path.name}...")
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for file_path in sorted(app_out_dir.rglob("*")):
            if file_path.is_file():
                arcname = Path(APP_NAME) / file_path.relative_to(app_out_dir)
                zf.write(file_path, arcname.as_posix())

    digest = sha256_file(zip_path)
    size_mb = zip_path.stat().st_size / (1024 * 1024)
    print(f"[OK] ZIP generado: {zip_path} ({size_mb:.2f} MB)")
    print(f"[SHA256] {digest}")
    (DIST_DIR / f"{APP_NAME}-{VERSION}-win64.zip.sha256").write_text(f"{digest}  {zip_path.name}\n", encoding="utf-8")

    # Si Inno Setup 6 (ISCC.exe) está disponible, generar también AnythingConvert-Setup-<version>.exe
    iscc_candidates = [
        shutil.which("ISCC"),
        str(Path.home() / "AppData" / "Local" / "Programs" / "Inno Setup 6" / "ISCC.exe"),
        r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        r"C:\Program Files\Inno Setup 6\ISCC.exe",
    ]
    iscc_exe = next((p for p in iscc_candidates if p and Path(p).exists()), None)
    iss_file = PROJECT_DIR / "installer.iss"
    if iscc_exe and iss_file.exists():
        print(f"[5/5] Compilando instalador .exe con Inno Setup ({iscc_exe})...")
        subprocess.run(
            [iscc_exe, f"/DMyAppVersion={VERSION}", str(iss_file)],
            cwd=str(PROJECT_DIR),
            check=True,
        )
        setup_exe = DIST_DIR / f"{APP_NAME}-Setup-{VERSION}.exe"
        if setup_exe.exists():
            exe_mb = setup_exe.stat().st_size / (1024 * 1024)
            exe_sha = sha256_file(setup_exe)
            print(f"[OK] Instalador EXE generado: {setup_exe} ({exe_mb:.2f} MB)")
            print(f"[SETUP SHA256] {exe_sha}")

    return zip_path


if __name__ == "__main__":
    build()
