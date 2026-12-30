"""
Integración con Windows de Anything Convert (HKCU, sin permisos de administrador):
- Acceso directo en el Escritorio.
- Menú contextual de clic derecho por tipo de archivo (imagen, video, audio, documento, comprimido).
"""

from __future__ import annotations

import os
import subprocess
import sys
import winreg
from pathlib import Path

APP_NAME = "Anything Convert"
MENU_KEY_NAME = "AnythingConvert"
CLASSES = r"Software\Classes\SystemFileAssociations"

# Claves de versiones anteriores (FlashImg) que se limpian al activar/desactivar
LEGACY_MENU_KEY_NAME = "FlashImgConvert"
LEGACY_SUBCOMMANDS_KEY = r"Software\Classes\FlashImg.ContextMenu"
LEGACY_SHORTCUT = "FlashImg - Conversor de Imágenes.lnk"

_IMG_EXT = ["dng", "cr2", "cr3", "nef", "arw", "raf", "orf", "rw2", "heic", "heif", "webp", "avif",
            "jxl", "svg", "psd", "dds", "tga", "exr", "hdr"]

MENUS = {
    "Image": {
        "label": "Convertir imagen",
        "targets": ["image"] + _IMG_EXT,
        "actions": [("PNG", "PNG"), ("JPG", "JPG (alta calidad)"), ("WEBP", "WEBP"), ("AVIF", "AVIF"),
                    ("SVG", "SVG (vector)"), ("ICO", "ICO (ícono)"), ("TIFF", "TIFF"), ("PDF", "PDF")],
    },
    "Video": {
        "label": "Convertir video",
        "targets": ["video", "mkv", "webm", "flv", "wmv", "m4v", "mpg", "3gp"],
        "actions": [("MP4", "MP4"), ("MKV", "MKV"), ("WEBM", "WEBM"), ("GIF", "GIF animado"),
                    ("MP3", "Extraer audio MP3")],
    },
    "Audio": {
        "label": "Convertir audio",
        "targets": ["audio", "flac", "opus", "m4a", "ogg", "wma", "aiff", "ac3"],
        "actions": [("MP3", "MP3"), ("WAV", "WAV"), ("FLAC", "FLAC"), ("M4A", "M4A"), ("OGG", "OGG")],
    },
    "Document": {
        "label": "Convertir documento",
        "targets": ["pdf", "epub", "mobi", "fb2", "xps"],
        "actions": [("PDF", "PDF"), ("TXT", "Texto TXT"), ("HTML", "HTML"), ("MD", "Markdown"), ("PNG", "Imagen PNG")],
    },
    "Archive": {
        "label": "Convertir comprimido",
        "targets": ["zip", "7z", "tar"],
        "actions": [("ZIP", "ZIP"), ("7Z", "7Z"), ("TAR.GZ", "TAR.GZ")],
    },
}


def _sub_key(name: str) -> str:
    return rf"Software\Classes\{MENU_KEY_NAME}.{name}"


def _target_path(target: str) -> str:
    return rf"{CLASSES}\{target}" if target in ("image", "video", "audio") else rf"{CLASSES}\.{target}"


def _is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_command_templates(project_dir: Path) -> tuple[str, str]:
    """Devuelve (comando_gui, comando_cli_prefijo) válidos tanto en dev como en .exe."""
    if _is_frozen():
        exe = str(Path(sys.executable).resolve())
        return f'"{exe}"', f'"{exe}" --cli'
    pyw = project_dir / ".venv" / "Scripts" / "pythonw.exe"
    if not pyw.exists():
        pyw = Path(sys.executable).with_name("pythonw.exe")
        if not pyw.exists():
            pyw = Path(sys.executable)
    app_script = project_dir / "app.py"
    engine = project_dir / "engine.py"
    return f'"{pyw}" "{app_script}"', f'"{pyw}" "{engine}"'


def is_context_menu_installed() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"{_target_path('image')}\shell\{MENU_KEY_NAME}"):
            return True
    except OSError:
        return False


def _delete_tree(subkey: str) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
            while True:
                try:
                    child = winreg.EnumKey(k, 0)
                except OSError:
                    break
                _delete_tree(rf"{subkey}\{child}")
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, subkey)
    except OSError:
        pass


def _cleanup_legacy() -> None:
    legacy_targets = ["image"] + _IMG_EXT
    for t in legacy_targets:
        _delete_tree(rf"{_target_path(t)}\shell\{LEGACY_MENU_KEY_NAME}")
    _delete_tree(LEGACY_SUBCOMMANDS_KEY)


def install_context_menu(project_dir: Path, icon_path: Path) -> None:
    gui_cmd, cli_prefix = get_command_templates(project_dir)
    icon = str(icon_path.resolve())
    _cleanup_legacy()

    for name, menu in MENUS.items():
        sub = _sub_key(name)
        for i, (code, label) in enumerate(menu["actions"], start=1):
            base = rf"{sub}\shell\{i:02d}_{code}"
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base) as k:
                winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, label)
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{base}\command") as ck:
                winreg.SetValueEx(ck, "", 0, winreg.REG_SZ, f'{cli_prefix} --quiet -f {code} "%1"')

        base = rf"{sub}\shell\99_open"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base) as k:
            winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, f"Abrir en {APP_NAME}…")
            winreg.SetValueEx(k, "CommandFlags", 0, winreg.REG_DWORD, 0x20)
            winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, icon)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{base}\command") as ck:
            winreg.SetValueEx(ck, "", 0, winreg.REG_SZ, f'{gui_cmd} "%1"')

        for target in menu["targets"]:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{_target_path(target)}\shell\{MENU_KEY_NAME}") as mk:
                winreg.SetValueEx(mk, "MUIVerb", 0, winreg.REG_SZ, f"{APP_NAME}: {menu['label']}")
                winreg.SetValueEx(mk, "Icon", 0, winreg.REG_SZ, icon)
                winreg.SetValueEx(mk, "ExtendedSubCommandsKey", 0, winreg.REG_SZ, f"{MENU_KEY_NAME}.{name}")


def uninstall_context_menu() -> None:
    for menu in MENUS.values():
        for target in menu["targets"]:
            _delete_tree(rf"{_target_path(target)}\shell\{MENU_KEY_NAME}")
    for name in MENUS:
        _delete_tree(_sub_key(name))
    _cleanup_legacy()


def _desktop_dir() -> Path:
    desktop = Path(os.path.expanduser("~")) / "Desktop"
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"],
        capture_output=True, text=True, check=False,
    )
    if res.returncode == 0 and res.stdout.strip():
        desktop = Path(res.stdout.strip())
    return desktop


def create_desktop_shortcut(project_dir: Path, icon_path: Path) -> Path:
    desktop = _desktop_dir()
    old = desktop / LEGACY_SHORTCUT
    try:
        old.unlink(missing_ok=True)
    except OSError:
        pass

    shortcut = desktop / f"{APP_NAME}.lnk"
    if _is_frozen():
        target_path = Path(sys.executable).resolve()
        arguments = ""
        work_dir = target_path.parent
    else:
        pyw = project_dir / ".venv" / "Scripts" / "pythonw.exe"
        if not pyw.exists():
            pyw = Path(sys.executable).with_name("pythonw.exe")
            if not pyw.exists():
                pyw = Path(sys.executable)
        target_path = pyw
        arguments = f'"{project_dir / "app.py"}"'
        work_dir = project_dir

    arg_ps = arguments.replace('"', '`"')
    ps = (
        f'$ws = New-Object -ComObject WScript.Shell; '
        f'$s = $ws.CreateShortcut("{shortcut}"); '
        f'$s.TargetPath = "{target_path}"; '
        f'$s.Arguments = "{arg_ps}"; '
        f'$s.WorkingDirectory = "{work_dir}"; '
        f'$s.IconLocation = "{icon_path.resolve()},0"; '
        f'$s.Description = "Anything Convert: convierte imagen, video, audio, documentos y comprimidos"; '
        f'$s.Save()'
    )
    subprocess.run(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
                   check=True, capture_output=True)
    return shortcut


def reveal_in_explorer(file_path: Path) -> None:
    if file_path.exists():
        subprocess.Popen(["explorer.exe", f"/select,{file_path.resolve()}"])
    elif file_path.parent.exists():
        os.startfile(str(file_path.parent.resolve()))
