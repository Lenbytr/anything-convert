"""
Auto-updater de Anything Convert contra GitHub Releases.
No requiere dependencias externas (usa urllib de la biblioteca estándar).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

from version import APP_VERSION, GITHUB_REPO

_LATEST_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
_USER_AGENT = f"AnythingConvert/{APP_VERSION}"


def parse_version(tag: str) -> Tuple[int, ...]:
    """Convierte etiquetas tipo 'v1.2.3' o '1.2' en tuplas comparables (1, 2, 3)."""
    cleaned = (tag or "").strip().lstrip("vV")
    nums = [int(x) for x in re.findall(r"\d+", cleaned)]
    return tuple(nums) if nums else (0,)


def is_newer_version(latest_tag: str, current_version: str = APP_VERSION) -> bool:
    a = list(parse_version(latest_tag))
    b = list(parse_version(current_version))
    width = max(len(a), len(b))
    a.extend([0] * (width - len(a)))
    b.extend([0] * (width - len(b)))
    return tuple(a) > tuple(b)


def check_for_updates(timeout: float = 5.0) -> Dict[str, object]:
    """Consulta el último Release en GitHub y devuelve si hay una actualización."""
    base = {
        "available": False,
        "current": APP_VERSION,
        "latest": APP_VERSION,
        "release_url": f"https://github.com/{GITHUB_REPO}/releases/latest",
        "setup_url": "",
        "zip_url": "",
        "notes": "",
        "error": "",
    }
    req = urllib.request.Request(
        _LATEST_API,
        headers={
            "User-Agent": _USER_AGENT,
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        base["error"] = f"GitHub respondió HTTP {exc.code}"
        return base
    except Exception as exc:
        base["error"] = f"Sin conexión para comprobar actualizaciones ({exc})"
        return base

    tag = str(data.get("tag_name") or "").strip()
    if not tag:
        return base

    assets = data.get("assets") or []
    setup_url = ""
    zip_url = ""
    for asset in assets:
        name = str(asset.get("name") or "")
        url = str(asset.get("browser_download_url") or "")
        if re.match(r"^AnythingConvert-Setup-.*\.exe$", name, re.IGNORECASE):
            setup_url = url
        elif re.match(r"^AnythingConvert-.*-win64\.zip$", name, re.IGNORECASE):
            zip_url = url

    latest_clean = tag.lstrip("vV")
    available = is_newer_version(tag, APP_VERSION)
    notes = str(data.get("body") or "").strip()
    if len(notes) > 400:
        notes = notes[:397] + "…"

    return {
        "available": available,
        "current": APP_VERSION,
        "latest": latest_clean,
        "release_url": str(data.get("html_url") or base["release_url"]),
        "setup_url": setup_url,
        "zip_url": zip_url,
        "notes": notes,
        "error": "",
    }


def download_and_run_updater(
    setup_url: str,
    release_url: str = "",
    on_progress: Optional[Callable[[int], None]] = None,
) -> Dict[str, object]:
    """
    Si la app corre empaquetada (.exe) y existe un instalador Setup.exe,
    lo descarga a %TEMP% y lo ejecuta silenciosamente con cierre/reapertura automática.
    En modo código fuente abre la página del Release en el navegador.
    """
    is_frozen = bool(getattr(sys, "frozen", False))
    fallback_url = release_url or f"https://github.com/{GITHUB_REPO}/releases/latest"

    if not is_frozen or not setup_url:
        try:
            os.startfile(fallback_url)
        except Exception:
            pass
        return {
            "ok": True,
            "should_exit": False,
            "message": "Se abrió la página de descarga del último Release en tu navegador.",
        }

    tmp_exe = Path(tempfile.gettempdir()) / f"AnythingConvert-Setup-update-{os.getpid()}.exe"
    req = urllib.request.Request(setup_url, headers={"User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            last_pct = -1
            with open(tmp_exe, "wb") as f:
                while True:
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if on_progress and total > 0:
                        pct = min(100, int(downloaded * 100 / total))
                        if pct != last_pct:
                            last_pct = pct
                            on_progress(pct)
    except Exception as exc:
        if tmp_exe.exists():
            tmp_exe.unlink(missing_ok=True)
        return {
            "ok": False,
            "should_exit": False,
            "message": f"No se pudo descargar la actualización: {exc}",
        }

    if not tmp_exe.exists() or tmp_exe.stat().st_size == 0:
        return {
            "ok": False,
            "should_exit": False,
            "message": "El archivo de actualización descargado está vacío.",
        }

    try:
        subprocess.Popen(
            [str(tmp_exe), "/SILENT", "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"],
            close_fds=True,
        )
    except Exception as exc:
        return {
            "ok": False,
            "should_exit": False,
            "message": f"No se pudo iniciar el instalador: {exc}",
        }

    return {
        "ok": True,
        "should_exit": True,
        "message": "Instalando actualización… la app se reiniciará automáticamente.",
    }
