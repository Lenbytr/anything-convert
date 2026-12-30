"""
Carpetas Vigiladas (Watch Folders) para Anything Convert.
Supervisa carpetas configuradas y ejecuta automáticamente una conversión o cadena
cuando llega un archivo nuevo y su tamaño se estabiliza (copia terminada).
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from converter import ConversionOptions
from engine import classify, convert_file
from pipelines import find_pipeline, run_pipeline


class FolderWatcher:
    def __init__(
        self,
        pipelines_file: Path,
        on_event: Optional[Callable[[dict], None]] = None,
        poll_interval: float = 2.5,
    ):
        self._pipelines_file = pipelines_file
        self._on_event = on_event
        self._poll_interval = poll_interval
        self._rules: List[dict] = []
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        # path_str -> (size, mtime_ns) vistos en el ciclo anterior
        self._seen_pending: Dict[str, Tuple[int, int]] = {}
        self._processed: set[str] = set()

    def set_rules(self, rules: List[dict]) -> None:
        with self._lock:
            self._rules = [dict(r) for r in rules if isinstance(r, dict) and r.get("folder")]

    def get_rules(self) -> List[dict]:
        with self._lock:
            return [dict(r) for r in self._rules]

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="WatchFolders", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def _emit(self, payload: dict) -> None:
        if self._on_event:
            try:
                self._on_event(payload)
            except Exception:
                pass

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            self.scan_once()
            self._stop_event.wait(self._poll_interval)

    def scan_once(self) -> int:
        """Ejecuta una pasada de vigilancia; devuelve cuántos archivos se procesaron."""
        processed_count = 0
        with self._lock:
            rules = [dict(r) for r in self._rules]

        for rule in rules:
            if self._stop_event.is_set():
                break
            if not rule.get("enabled", True):
                continue

            folder = Path(str(rule["folder"]))
            if not folder.is_dir():
                continue

            out_dir_str = str(rule.get("output_dir") or "").strip()
            out_dir = Path(out_dir_str) if out_dir_str else folder / "Convertidos"
            out_dir.mkdir(parents=True, exist_ok=True)
            out_resolved = out_dir.resolve()

            for entry in sorted(folder.iterdir()):
                if self._stop_event.is_set():
                    break
                if not entry.is_file():
                    continue
                if entry.name.endswith(".__part__"):
                    continue
                if classify(entry) is None:
                    continue
                try:
                    if entry.resolve().parent == out_resolved:
                        continue
                    stat = entry.stat()
                except OSError:
                    continue

                key = f"{rule.get('id', folder)}::{entry.resolve()}"
                if key in self._processed:
                    continue

                sig = (stat.st_size, stat.st_mtime_ns)
                prev = self._seen_pending.get(key)
                if prev is None or prev != sig or stat.st_size == 0:
                    self._seen_pending[key] = sig
                    continue

                # Archivo estable: procesar
                self._processed.add(key)
                self._seen_pending.pop(key, None)

                mode = str(rule.get("mode") or "format")
                target = str(rule.get("target") or "WEBP")
                base_opts = ConversionOptions(
                    target_format=target if mode == "format" else "WEBP",
                    quality=int(rule.get("quality") or 88),
                    raw_mode=str(rule.get("raw_mode") or "quality"),
                    output_dir=out_dir,
                    overwrite=False,
                )

                if mode == "pipeline":
                    pipe = find_pipeline(self._pipelines_file, target)
                    if pipe:
                        res = run_pipeline([entry], pipe, base_opts, cancel_event=self._stop_event)
                        processed_count += 1
                        self._emit(
                            {
                                "success": res.success,
                                "source": entry.name,
                                "output": res.outputs[0].name if res.outputs else "",
                                "output_folder": str(out_dir),
                                "message": res.summary if res.success else res.error,
                            }
                        )
                else:
                    res = convert_file(entry, base_opts)
                    processed_count += 1
                    self._emit(
                        {
                            "success": res.success,
                            "source": entry.name,
                            "output": res.output_path.name if res.output_path else "",
                            "output_folder": str(out_dir),
                            "message": (
                                f"Vigilada: {entry.name} → {res.output_path.name}"
                                if res.success and res.output_path
                                else f"Vigilada error ({entry.name}): {res.error}"
                            ),
                        }
                    )

        return processed_count
