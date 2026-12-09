"""Shared thread-safe persistent isolated Python 3.11 ML worker manager."""

import atexit
import json
import queue
import subprocess
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.core.config import resolve_project_path, settings


def isolated_ml_python_path() -> Optional[Path]:
    return resolve_project_path(settings.WILDLIFE_ML_PYTHON_PATH)


def isolated_ml_python_available(worker_script: Path) -> bool:
    py_path = isolated_ml_python_path()
    return bool(py_path is not None and py_path.exists() and py_path.is_file() and worker_script.exists())


class PersistentWorkerClient:
    """Manage a persistent subprocess running inside research/.venv-ml via JSON-lines IPC."""

    def __init__(self, worker_script: Path) -> None:
        self.worker_script = worker_script
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen[str]] = None
        self._line_queue: Optional[queue.Queue[Optional[str]]] = None
        self._key: Optional[Tuple[str, str, float]] = None
        atexit.register(self.shutdown)

    def _stop_locked(self) -> None:
        if self._proc is not None:
            try:
                if self._proc.poll() is None and self._proc.stdin:
                    self._proc.stdin.write(json.dumps({"cmd": "shutdown"}) + "\n")
                    self._proc.stdin.flush()
                    self._proc.wait(timeout=2)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
        self._proc = None
        self._line_queue = None
        self._key = None

    def shutdown(self) -> None:
        with self._lock:
            self._stop_locked()

    @staticmethod
    def _pump_stdout(proc: subprocess.Popen[str], out_q: queue.Queue[Optional[str]]) -> None:
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                out_q.put(line)
        except Exception:
            pass
        finally:
            out_q.put(None)

    def _ensure_started_locked(
        self,
        py_path: Path,
        weights_path: Path,
        startup_timeout: float,
        extra_args: Optional[List[str]] = None,
    ) -> Optional[str]:
        mtime = weights_path.stat().st_mtime
        wanted = (str(py_path.resolve()), str(weights_path.resolve()), mtime)
        if self._proc is not None and self._proc.poll() is None and self._key == wanted:
            return None

        self._stop_locked()
        cmd = [
            str(py_path),
            str(self.worker_script),
            "--serve",
            "--weights",
            str(weights_path),
        ]
        if extra_args:
            cmd.extend(extra_args)

        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
        except OSError as exc:
            return f"Isolated ML worker could not start: {exc}"

        out_q: queue.Queue[Optional[str]] = queue.Queue()
        reader = threading.Thread(target=self._pump_stdout, args=(proc, out_q), daemon=True)
        reader.start()

        while True:
            try:
                raw_line = out_q.get(timeout=startup_timeout)
            except queue.Empty:
                stderr_msg = ""
                try:
                    proc.kill()
                    if proc.stderr:
                        stderr_msg = proc.stderr.read().strip()
                except Exception:
                    pass
                detail = f" ({stderr_msg})" if stderr_msg else ""
                return f"Isolated ML worker cold-start timed out after {int(startup_timeout)}s{detail}."

            if raw_line is None:
                err_txt = ""
                try:
                    if proc.stderr:
                        err_txt = proc.stderr.read().strip()
                except Exception:
                    pass
                return f"Isolated ML worker exited during startup: {err_txt or f'code {proc.poll()}'}"

            cleaned = raw_line.strip()
            if not cleaned:
                continue
            try:
                handshake = json.loads(cleaned)
            except json.JSONDecodeError:
                continue
            if handshake.get("ok") and handshake.get("ready"):
                self._proc = proc
                self._line_queue = out_q
                self._key = wanted
                return None
            err_detail = handshake.get("error") or cleaned
            try:
                proc.kill()
            except Exception:
                pass
            return f"Isolated ML worker startup error: {err_detail}"

    def request(
        self,
        weights_path: Path,
        payload: Dict[str, Any],
        request_timeout: Optional[float] = None,
        extra_args: Optional[List[str]] = None,
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        py_path = isolated_ml_python_path()
        if py_path is None or not py_path.is_file() or not self.worker_script.exists():
            return None, "Isolated ML Python environment is unavailable."

        req_timeout = float(request_timeout or settings.WILDLIFE_DETECTION_TIMEOUT_SECONDS)
        startup_timeout = max(req_timeout, 120.0)

        with self._lock:
            start_err = self._ensure_started_locked(py_path, weights_path, startup_timeout, extra_args=extra_args)
            if start_err is not None:
                return None, start_err

            assert self._proc is not None and self._proc.stdin is not None and self._line_queue is not None
            try:
                self._proc.stdin.write(json.dumps(payload) + "\n")
                self._proc.stdin.flush()
            except Exception as exc:
                self._stop_locked()
                return None, f"Failed writing request to isolated ML worker: {exc}"

            while True:
                try:
                    raw_line = self._line_queue.get(timeout=req_timeout)
                except queue.Empty:
                    self._stop_locked()
                    return None, f"Isolated ML worker inference timed out after {int(req_timeout)}s."
                if raw_line is None:
                    self._stop_locked()
                    return None, "Isolated ML worker closed unexpectedly during inference."
                cleaned = raw_line.strip()
                if not cleaned:
                    continue
                try:
                    resp = json.loads(cleaned)
                except json.JSONDecodeError:
                    continue
                return resp, None
