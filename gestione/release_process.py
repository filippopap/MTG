"""Run verification commands with live output, heartbeat and bounded execution."""
from __future__ import annotations

import os
import queue
import signal
import subprocess
import sys
import threading
import time


def configure_utf8_output():
    """Preserve Unicode progress markers in redirected Windows logs."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")


def _stop_tree(process):
    """Stop the command and its children, including npm/Chromium workers."""
    if os.name == "nt":
        if process.poll() is not None:
            return
        try:
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=10, check=False,
            )
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        if os.name != "nt":
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        else:
            process.kill()
        process.wait()


def run_logged(args, *, label, cwd, env, timeout, emit=print, heartbeat=15, cancel=None):
    """Stream combined output; fail closed on nonzero exit, timeout or interruption."""
    args = [str(arg) for arg in args]
    started = time.monotonic()
    emit(f"INIZIO {label} (timeout {timeout:g}s)")
    options = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
               if os.name == "nt" else {"start_new_session": True})
    try:
        process = subprocess.Popen(
            args, cwd=cwd, env=env, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace", bufsize=1, **options,
        )
    except OSError as exc:
        emit(f"ERRORE {label}: {exc}")
        raise
    lines = queue.Queue()
    done = object()

    def read():
        try:
            for line in process.stdout:
                lines.put(line.rstrip("\r\n"))
        finally:
            lines.put(done)

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    next_heartbeat = started + heartbeat
    eof = False
    try:
        while not eof or process.poll() is None:
            if cancel is not None:
                cancel()
            now = time.monotonic()
            elapsed = now - started
            if elapsed >= timeout:
                emit(f"TIMEOUT {label}: superato il limite di {timeout:g}s")
                raise subprocess.TimeoutExpired(args, timeout)
            if now >= next_heartbeat:
                emit(f"IN CORSO {label}: {elapsed:.0f}s trascorsi")
                next_heartbeat = now + heartbeat
            try:
                line = lines.get(timeout=min(.25, max(.01, timeout - elapsed)))
            except queue.Empty:
                continue
            if line is done:
                eof = True
            else:
                emit(line)
        if process.returncode:
            emit(f"ERRORE {label}: codice {process.returncode} dopo {time.monotonic()-started:.1f}s")
            raise subprocess.CalledProcessError(process.returncode, args)
        emit(f"OK {label} ({time.monotonic()-started:.1f}s)")
    except BaseException:
        _stop_tree(process)
        raise
    finally:
        reader.join(timeout=2)
        if not reader.is_alive():
            process.stdout.close()
