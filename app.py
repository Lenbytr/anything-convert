"""
Anything Convert — aplicación de escritorio local con interfaz Apple Liquid Glass (WebView2)
y motor multihilo para imágenes, video, audio, documentos, comprimidos, cadenas y vigilancia.
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import webview
from PIL import Image, ImageGrab
from webview.dom import DOMEventHandler

from converter import ConversionOptions, convert_batch, format_bytes, parse_hex_color
from engine import (
    COMPAT,
    DEFAULTS,
    badge_kind,
    catalog_payload,
    classify,
    collect_files,
    convert_file,
    dump_catalog_js,
    file_dialog_types,
    make_thumbnail,
)
from icon_gen import ensure_app_icon
from media_codecs import terminate_active_processes
from pipelines import (
    delete_pipeline as remove_pipeline,
    find_pipeline,
    load_pipelines,
    run_pipeline,
    upsert_pipeline,
)
from updater import check_for_updates, download_and_run_updater
from version import APP_NAME, APP_VERSION
from watcher import FolderWatcher
from windows_integration import (
    create_desktop_shortcut,
    install_context_menu,
    is_context_menu_installed,
    reveal_in_explorer,
    uninstall_context_menu,
)

IS_FROZEN = getattr(sys, "frozen", False)
PROJECT_DIR = Path(sys.executable).resolve().parent if IS_FROZEN else Path(__file__).resolve().parent
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", PROJECT_DIR)) if IS_FROZEN else PROJECT_DIR
UI_DIR = RESOURCE_DIR / "ui"
ASSETS_DIR = RESOURCE_DIR / "assets"
if IS_FROZEN:
    _config_dir = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "AnythingConvert"
    _config_dir.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE = _config_dir / "settings.json"
    PIPELINES_FILE = _config_dir / "pipelines.json"
else:
    SETTINGS_FILE = PROJECT_DIR / "settings.json"
    PIPELINES_FILE = PROJECT_DIR / "pipelines.json"


def load_saved_settings() -> dict:
    defaults: Dict[str, Any] = {
        "active_category": "image",
        "targets_by_category": dict(DEFAULTS),
        "quality": 92,
        "auto_convert": True,
        "auto_check_updates": True,
        "always_on_top": False,
        "raw_mode": "quality",
        "resize_preset": "original",
        "svg_mode": "trace_color",
        "bg_color": "#FFFFFF",
        "dest_mode": "same",
        "custom_output_dir": "",
        "lossless": False,
        "merge_pdf": False,
        "overwrite": False,
        "watch_folders": [],
    }
    if SETTINGS_FILE.exists():
        try:
            saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            defaults.update({k: v for k, v in saved.items() if k != "targets_by_category"})
            if isinstance(saved.get("targets_by_category"), dict):
                merged = dict(DEFAULTS)
                for cat, code in saved["targets_by_category"].items():
                    if cat in COMPAT and code in COMPAT[cat]:
                        merged[cat] = code
                defaults["targets_by_category"] = merged
            if not isinstance(defaults.get("watch_folders"), list):
                defaults["watch_folders"] = []
        except Exception:
            pass
    if defaults["active_category"] not in COMPAT:
        defaults["active_category"] = "image"
    return defaults


def build_item_descriptor(file_path: Path) -> dict:
    try:
        sz = file_path.stat().st_size
    except OSError:
        sz = 0
    low = file_path.name.lower()
    if low.endswith(".tar.gz"):
        ext = "TAR.GZ"
    elif low.endswith(".tar.bz2"):
        ext = "TAR.BZ2"
    elif low.endswith(".tar.xz"):
        ext = "TAR.XZ"
    else:
        ext = file_path.suffix.upper().lstrip(".") or "ARCH"
    cat = classify(file_path) or "image"
    return {
        "id": uuid.uuid4().hex[:12],
        "path": str(file_path.resolve()),
        "name": file_path.name,
        "ext": ext,
        "category": cat,
        "kind": badge_kind(file_path),
        "size_bytes": sz,
        "size_text": format_bytes(sz),
    }


class AnythingConvertAPI:
    """API Python expuesta a la interfaz Liquid Glass (prefijo '_' en atributos internos)."""

    def __init__(self, icon_path: Path, initial_paths: Optional[List[str]] = None):
        self._window: Optional[webview.Window] = None
        self._icon_path = icon_path
        self._initial_paths = initial_paths or []
        self._cancel_event = threading.Event()
        self._watcher = FolderWatcher(PIPELINES_FILE, on_event=self._on_watch_event, poll_interval=2.5)
        self._watcher.set_rules(load_saved_settings().get("watch_folders") or [])

    def _attach_window(self, window: webview.Window) -> None:
        self._window = window

    def _start_services(self) -> None:
        self._watcher.start()

    def _stop_services(self) -> None:
        self._cancel_event.set()
        self._watcher.stop()
        terminate_active_processes()

    def _on_watch_event(self, payload: dict) -> None:
        self._emit("onWatchFolderEvent", payload)

    def get_initial_state(self) -> dict:
        settings = load_saved_settings()
        initial_items = (
            [build_item_descriptor(p) for p in collect_files(self._initial_paths)]
            if self._initial_paths
            else []
        )
        return {
            "app_name": APP_NAME,
            "version": APP_VERSION,
            "is_frozen": IS_FROZEN,
            "catalog": catalog_payload(),
            "settings": settings,
            "pipelines": load_pipelines(PIPELINES_FILE),
            "watch_folders": self._watcher.get_rules(),
            "context_menu_installed": is_context_menu_installed(),
            "initial_items": initial_items,
        }

    def save_settings(self, new_settings: dict) -> bool:
        try:
            current = load_saved_settings()
            current.update(new_settings)
            SETTINGS_FILE.write_text(json.dumps(current, indent=2, ensure_ascii=False), encoding="utf-8")
            return True
        except Exception:
            return False

    def set_always_on_top(self, enabled: bool) -> bool:
        if self._window is not None:
            self._window.on_top = bool(enabled)
        return True

    def toggle_context_menu(self) -> dict:
        try:
            if is_context_menu_installed():
                uninstall_context_menu()
                return {"installed": False, "message": "Menú de clic derecho desactivado"}
            install_context_menu(PROJECT_DIR, self._icon_path)
            return {"installed": True, "message": "Menú de clic derecho activado en Windows"}
        except Exception as exc:
            return {"installed": is_context_menu_installed(), "message": f"Error: {exc}"}

    def make_desktop_shortcut(self) -> dict:
        try:
            lnk = create_desktop_shortcut(PROJECT_DIR, self._icon_path)
            return {"ok": True, "message": f"Acceso directo creado: {lnk.name}"}
        except Exception as exc:
            return {"ok": False, "message": f"Error al crear acceso directo: {exc}"}

    # ------------------------------------------------------------------
    # Auto-updater
    # ------------------------------------------------------------------
    def check_updates(self) -> dict:
        return check_for_updates(timeout=6.0)

    def install_update(self, setup_url: str, release_url: str = "") -> dict:
        def on_prog(pct: int) -> None:
            self._emit("onUpdateDownloadProgress", {"pct": pct})

        def worker() -> None:
            res = download_and_run_updater(setup_url, release_url, on_progress=on_prog)
            self._emit("onUpdateInstallResult", res)
            if res.get("should_exit") and self._window is not None:
                time.sleep(0.5)
                self._stop_services()
                try:
                    self._window.destroy()
                except Exception:
                    os._exit(0)

        threading.Thread(target=worker, daemon=True).start()
        return {"started": True}

    # ------------------------------------------------------------------
    # Cadenas de bloques (Pipelines)
    # ------------------------------------------------------------------
    def get_pipelines(self) -> List[dict]:
        return load_pipelines(PIPELINES_FILE)

    def save_pipeline(self, data: dict) -> List[dict]:
        upsert_pipeline(PIPELINES_FILE, data)
        return load_pipelines(PIPELINES_FILE)

    def delete_pipeline(self, pid: str) -> List[dict]:
        remove_pipeline(PIPELINES_FILE, pid)
        return load_pipelines(PIPELINES_FILE)

    def run_pipeline_batch(self, paths: List[str], pipeline_id: str, ui_settings: Dict[str, Any]) -> bool:
        pipe = find_pipeline(PIPELINES_FILE, pipeline_id)
        if not pipe or not paths:
            return False
        self._cancel_event.clear()
        threading.Thread(
            target=self._run_pipeline_worker,
            args=(paths, pipe, ui_settings),
            daemon=True,
        ).start()
        return True

    def _run_pipeline_worker(self, paths: List[str], pipe: dict, ui_settings: Dict[str, Any]) -> None:
        out_dir: Optional[Path] = None
        if ui_settings.get("dest_mode") == "custom" and ui_settings.get("custom_output_dir"):
            out_dir = Path(ui_settings["custom_output_dir"])
        base_opts = ConversionOptions(
            target_format="WEBP",
            quality=int(ui_settings.get("quality", 92)),
            lossless=bool(ui_settings.get("lossless", False)),
            raw_mode=ui_settings.get("raw_mode", "quality"),
            resize_preset=ui_settings.get("resize_preset", "original"),
            svg_mode=ui_settings.get("svg_mode", "trace_color"),
            output_dir=out_dir,
            overwrite=bool(ui_settings.get("overwrite", False)),
            bg_color=parse_hex_color(ui_settings.get("bg_color", "#FFFFFF")),
        )

        def on_prog(msg: str, done: int, total: int) -> None:
            self._emit("onPipelineProgress", {"message": msg, "done": done, "total": total})

        file_paths = [Path(p) for p in paths if Path(p).exists()]
        res = run_pipeline(file_paths, pipe, base_opts, on_progress=on_prog, cancel_event=self._cancel_event)
        out_folder = str(res.outputs[0].parent) if res.outputs else ""
        self._emit(
            "onPipelineDone",
            {
                "success": res.success,
                "message": res.summary if res.success else (res.error or "Error en la cadena"),
                "output_folder": out_folder,
                "outputs": [str(p) for p in res.outputs],
            },
        )

    # ------------------------------------------------------------------
    # Carpetas Vigiladas (Watch Folders)
    # ------------------------------------------------------------------
    def get_watch_folders(self) -> List[dict]:
        return self._watcher.get_rules()

    def save_watch_folders(self, rules: List[dict]) -> List[dict]:
        clean = []
        for r in rules or []:
            if not isinstance(r, dict) or not str(r.get("folder") or "").strip():
                continue
            clean.append(
                {
                    "id": str(r.get("id") or uuid.uuid4().hex[:8]),
                    "folder": str(r["folder"]).strip(),
                    "output_dir": str(r.get("output_dir") or "").strip(),
                    "mode": "pipeline" if r.get("mode") == "pipeline" else "format",
                    "target": str(r.get("target") or "WEBP"),
                    "quality": int(r.get("quality") or 88),
                    "raw_mode": str(r.get("raw_mode") or "quality"),
                    "enabled": bool(r.get("enabled", True)),
                }
            )
        self._watcher.set_rules(clean)
        self.save_settings({"watch_folders": clean})
        return clean

    # ------------------------------------------------------------------
    # Cancelación y Entrada de Archivos
    # ------------------------------------------------------------------
    def cancel_batch(self) -> dict:
        self._cancel_event.set()
        killed = terminate_active_processes()
        return {"cancelled": True, "killed": killed}

    def pick_files(self) -> List[dict]:
        if not self._window:
            return []
        selected = self._window.create_file_dialog(
            webview.FileDialog.OPEN, allow_multiple=True, file_types=file_dialog_types()
        )
        return [build_item_descriptor(p) for p in collect_files(selected)] if selected else []

    def pick_folder(self) -> List[dict]:
        if not self._window:
            return []
        selected = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        if not selected:
            return []
        folder = selected[0] if isinstance(selected, (list, tuple)) else selected
        return [build_item_descriptor(p) for p in collect_files([folder])]

    def pick_output_folder(self) -> str:
        if not self._window:
            return ""
        selected = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        if not selected:
            return ""
        folder = selected[0] if isinstance(selected, (list, tuple)) else selected
        return str(folder)

    def ingest_dropped_blob(self, filename: str, b64_data: str) -> List[dict]:
        try:
            raw_bytes = base64.b64decode(b64_data)
            drop_dir = Path(os.path.expanduser("~")) / "Pictures" / "Anything Convert"
            drop_dir.mkdir(parents=True, exist_ok=True)
            safe_name = Path(filename).name or f"Archivo_{datetime.now().strftime('%H%M%S')}.png"
            target = drop_dir / safe_name
            if target.exists():
                target = drop_dir / f"{target.stem}_{datetime.now().strftime('%H%M%S')}{target.suffix}"
            target.write_bytes(raw_bytes)
            return [build_item_descriptor(p) for p in collect_files([target])]
        except Exception:
            return []

    def paste_clipboard(self) -> dict:
        try:
            clip = ImageGrab.grabclipboard()
        except Exception as exc:
            return {"items": [], "message": f"Error al leer el portapapeles: {exc}"}
        if clip is None:
            return {"items": [], "message": "El portapapeles está vacío"}
        if isinstance(clip, list):
            found = collect_files(clip)
            return {
                "items": [build_item_descriptor(p) for p in found],
                "message": (
                    f"{len(found)} archivo(s) pegados"
                    if found
                    else "Ningún archivo compatible en el portapapeles"
                ),
            }
        if isinstance(clip, Image.Image):
            settings = load_saved_settings()
            if settings.get("dest_mode") == "custom" and settings.get("custom_output_dir"):
                dest_dir = Path(settings["custom_output_dir"])
            else:
                dest_dir = Path(os.path.expanduser("~")) / "Pictures" / "Anything Convert"
            dest_dir.mkdir(parents=True, exist_ok=True)
            snap = dest_dir / f"Portapapeles_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            clip.save(snap, format="PNG")
            return {
                "items": [build_item_descriptor(snap)],
                "message": "Imagen pegada desde el portapapeles",
            }
        return {"items": [], "message": "Contenido del portapapeles no compatible"}

    def get_thumbnail(self, file_path_str: str) -> str:
        return make_thumbnail(Path(file_path_str), size=96)

    def open_file(self, file_path_str: str) -> None:
        p = Path(file_path_str)
        if p.exists():
            os.startfile(str(p))

    def open_folder(self, folder_path_str: str) -> None:
        p = Path(folder_path_str)
        if p.exists():
            os.startfile(str(p))

    def reveal_file(self, file_path_str: str) -> None:
        reveal_in_explorer(Path(file_path_str))

    def start_batch(self, jobs: List[Dict[str, Any]], ui_settings: Dict[str, Any]) -> bool:
        self._cancel_event.clear()
        threading.Thread(target=self._run_batch, args=(jobs, ui_settings), daemon=True).start()
        return True

    def _emit(self, fn_name: str, payload: dict) -> None:
        if not self._window:
            return
        try:
            self._window.evaluate_js(
                f"window.{fn_name} && window.{fn_name}({json.dumps(payload, ensure_ascii=False)});"
            )
        except Exception:
            pass

    def _run_batch(self, jobs: List[Dict[str, Any]], ui_settings: Dict[str, Any]) -> None:
        t0 = time.perf_counter()
        total = len(jobs)
        if total == 0:
            return

        out_dir: Optional[Path] = None
        if ui_settings.get("dest_mode") == "custom" and ui_settings.get("custom_output_dir"):
            out_dir = Path(ui_settings["custom_output_dir"])
        bg_rgb = parse_hex_color(ui_settings.get("bg_color", "#FFFFFF"))
        merge_pdf = bool(ui_settings.get("merge_pdf", False))

        # Unir lote de imágenes en un solo PDF
        if (
            merge_pdf
            and total > 1
            and all(j.get("target_format", "").upper() == "PDF" for j in jobs)
            and all(classify(Path(j["path"])) == "image" for j in jobs)
        ):
            opts = ConversionOptions(
                target_format="PDF",
                quality=int(ui_settings.get("quality", 92)),
                lossless=bool(ui_settings.get("lossless", False)),
                raw_mode=ui_settings.get("raw_mode", "quality"),
                resize_preset=ui_settings.get("resize_preset", "original"),
                output_dir=out_dir,
                overwrite=bool(ui_settings.get("overwrite", False)),
                bg_color=bg_rgb,
                merge_pdf=True,
            )
            res = (convert_batch([Path(j["path"]) for j in jobs], opts, cancel_event=self._cancel_event) or [None])[0]
            for i, j in enumerate(jobs, start=1):
                if res and res.success and res.output_path:
                    self._emit(
                        "onConversionItemProgress",
                        {
                            "id": j["id"],
                            "done": i,
                            "total": total,
                            "success": True,
                            "output_path": str(res.output_path),
                            "output_folder": str(res.output_path.parent),
                            "output_size_text": format_bytes(res.output_bytes),
                            "diff_pct": 0,
                            "diff_text": res.dimensions,
                            "elapsed_ms": res.elapsed_ms,
                        },
                    )
                else:
                    self._emit(
                        "onConversionItemProgress",
                        {
                            "id": j["id"],
                            "done": i,
                            "total": total,
                            "success": False,
                            "error": res.error if res else "Error PDF",
                        },
                    )
            self._emit(
                "onConversionBatchDone",
                {
                    "message": f"PDF combinado listo en {(time.perf_counter() - t0) * 1000:.0f} ms ({total} páginas)",
                },
            )
            return

        max_workers = min(6, max(2, os.cpu_count() or 4))
        done_count = ok_count = total_src = total_out = 0

        def run_one(job: Dict[str, Any]):
            job_id = job["id"]
            if self._cancel_event.is_set():
                return job_id, None
            opts = ConversionOptions(
                target_format=str(job.get("target_format", "PNG")).upper(),
                quality=int(ui_settings.get("quality", 92)),
                lossless=bool(ui_settings.get("lossless", False)),
                raw_mode=ui_settings.get("raw_mode", "quality"),
                resize_preset=ui_settings.get("resize_preset", "original"),
                svg_mode=ui_settings.get("svg_mode", "trace_color"),
                output_dir=out_dir,
                overwrite=bool(ui_settings.get("overwrite", False)),
                bg_color=bg_rgb,
            )
            cb = lambda frac: self._emit("onConversionItemLive", {"id": job_id, "pct": int(round(frac * 100))})
            return job_id, convert_file(Path(job["path"]), opts, progress_cb=cb, cancel_event=self._cancel_event)

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            for fut in as_completed([pool.submit(run_one, j) for j in jobs]):
                job_id, res = fut.result()
                done_count += 1
                if res is None:
                    self._emit(
                        "onConversionItemProgress",
                        {"id": job_id, "done": done_count, "total": total, "success": False, "error": "Cancelado"},
                    )
                    continue
                if res.success and res.output_path:
                    ok_count += 1
                    total_src += res.source_bytes
                    total_out += res.output_bytes
                    diff_pct, diff_text = 0.0, "OK"
                    if res.source_bytes > 0:
                        diff_pct = ((res.output_bytes - res.source_bytes) / res.source_bytes) * 100.0
                        diff_text = f"{'+' if diff_pct > 0 else ''}{diff_pct:.0f}%"
                    out_folder = str(res.output_path if res.output_path.is_dir() else res.output_path.parent)
                    self._emit(
                        "onConversionItemProgress",
                        {
                            "id": job_id,
                            "done": done_count,
                            "total": total,
                            "success": True,
                            "output_path": str(res.output_path),
                            "output_folder": out_folder,
                            "output_size_text": format_bytes(res.output_bytes),
                            "diff_pct": diff_pct,
                            "diff_text": diff_text,
                            "elapsed_ms": res.elapsed_ms,
                        },
                    )
                else:
                    self._emit(
                        "onConversionItemProgress",
                        {
                            "id": job_id,
                            "done": done_count,
                            "total": total,
                            "success": False,
                            "error": res.error,
                        },
                    )

        elapsed = time.perf_counter() - t0
        t_str = f"{elapsed * 1000:.0f} ms" if elapsed < 1.0 else f"{elapsed:.2f} s"
        if self._cancel_event.is_set():
            msg = f"Lote cancelado ({ok_count} de {total} completados)"
        else:
            saving = ""
            if total_src > 0 and total_out > 0:
                pct = ((total_out - total_src) / total_src) * 100.0
                saving = f" · {format_bytes(total_src)} → {format_bytes(total_out)} ({'+' if pct > 0 else ''}{pct:.0f}%)"
            fail = total - ok_count
            msg = (
                f"{ok_count} archivo(s) convertidos en {t_str}{saving}"
                if fail == 0
                else f"Terminado en {t_str}: {ok_count} convertidos, {fail} con error"
            )
        self._emit("onConversionBatchDone", {"message": msg})


def bind_native_dom_drop(window: webview.Window) -> None:
    def on_drop(e):
        raw_paths = [
            f.get("pywebviewFullPath") or f.get("path")
            for f in e.get("dataTransfer", {}).get("files", [])
            if f.get("pywebviewFullPath") or f.get("path")
        ]
        if raw_paths:
            descriptors = [build_item_descriptor(p) for p in collect_files(raw_paths)]
            payload = json.dumps(descriptors, ensure_ascii=False)
            window.evaluate_js(f"window.onNativeFilesDropped && window.onNativeFilesDropped({payload});")

    window.dom.document.events.drop += DOMEventHandler(on_drop, True, False)


def _attach_parent_console_if_needed() -> None:
    if not IS_FROZEN or os.name != "nt":
        return
    if sys.stdout is None or sys.stderr is None:
        try:
            ctypes.windll.kernel32.AttachConsole(-1)
        except Exception:
            pass
    if sys.stdout is None:
        try:
            sys.stdout = open("CONOUT$", "w", encoding="utf-8", errors="replace")
        except OSError:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        try:
            sys.stderr = open("CONOUT$", "w", encoding="utf-8", errors="replace")
        except OSError:
            sys.stderr = open(os.devnull, "w", encoding="utf-8")


def main() -> None:
    argv = sys.argv[1:]
    if "--cli" in argv:
        from engine import run_cli

        _attach_parent_console_if_needed()
        cli_args = [a for a in argv if a != "--cli"]
        raise SystemExit(run_cli(cli_args))

    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AnythingConvert.Desktop.1")
    except Exception:
        pass

    icon_path = ASSETS_DIR / "anything_convert.ico"
    if not IS_FROZEN:
        icon_path = ensure_app_icon(ASSETS_DIR)
        dump_catalog_js(UI_DIR / "catalog.js")
    elif not icon_path.exists():
        icon_path = ensure_app_icon(ASSETS_DIR)

    saved = load_saved_settings()
    api = AnythingConvertAPI(icon_path=icon_path, initial_paths=argv)

    window = webview.create_window(
        title=APP_NAME,
        url=(UI_DIR / "index.html").resolve().as_uri(),
        js_api=api,
        width=1120,
        height=740,
        min_size=(900, 580),
        background_color="#06070B",
        on_top=bool(saved.get("always_on_top", False)),
        text_select=True,
    )
    api._attach_window(window)
    window.events.closing += api._stop_services
    api._start_services()
    webview.start(bind_native_dom_drop, window, gui="edgechromium", icon=str(icon_path), debug=False)


if __name__ == "__main__":
    main()
