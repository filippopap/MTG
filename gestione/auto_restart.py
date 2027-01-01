"""Supervise isolated verified Web releases, with health-gated rollback."""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import shutil
import signal
import secrets
import subprocess
import sys
import time

from core.runtime import data_dir
from core.health_identity import TOKEN_ENV

ROOT = Path(__file__).resolve().parents[1]
CODE_DIRS = ("gestione", "core", "desktop", "practice", "services", "shared", "webapp")
SKIP = {".git", "__pycache__", "node_modules", ".angular", ".idea", ".venv"}
FRONT_CONFIG = {"angular.json", "package.json", "package-lock.json", "tsconfig.json"}
REQUIREMENTS = {"requirements.txt", "requirements-web.txt"}
LOG = logging.getLogger("mtg-reload")


def snapshot(root):
    """Only application inputs; never databases, user data, logs or caches."""
    result = {}
    paths = list(root.glob("*.py")) + [root / name for name in REQUIREMENTS]
    for folder in (*CODE_DIRS, "frontend/src", "web_dist"):
        for base, dirs, files in os.walk(root / folder):
            dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith(".")]
            paths.extend(Path(base) / f for f in files)
    paths.extend(root / "frontend" / name for name in FRONT_CONFIG)
    for path in paths:
        name = path.relative_to(root).as_posix()
        if name.split("/")[0] in CODE_DIRS and path.suffix not in {".py", ".json", ".sql", ".html", ".css", ".js"}:
            continue
        try:
            if path.is_file():
                stat = path.stat()
                result[name] = (stat.st_mtime_ns, stat.st_size)
        except FileNotFoundError:
            pass  # editor/Git may replace a file atomically
    return result


def changes(old, new):
    return {p for p in old.keys() | new.keys() if old.get(p) != new.get(p)}


def frontend_signature(snap, prefix):
    items = sorted((p, v) for p, v in snap.items() if p.startswith(prefix))
    return hashlib.sha256(json.dumps(items).encode()).hexdigest()[:20]


def run_checked(args, cwd=ROOT, timeout=600, **kwargs):
    return subprocess.run(args, cwd=cwd, check=True, timeout=timeout, **kwargs)


def find_exe(name):
    exe = shutil.which(name)
    if not exe and os.name == "nt" and name == "git":
        candidate = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "cmd" / "git.exe"
        if candidate.is_file():
            exe = str(candidate)
    if not exe:
        raise RuntimeError(f"{name} non trovato nel PATH.")
    return exe


def stop_child(child):
    if child is None or child.poll() is not None:
        return
    try:
        if os.name == "nt":
            child.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            child.send_signal(signal.SIGINT)
        child.wait(timeout=10)
        return
    except (OSError, subprocess.TimeoutExpired):
        pass
    child.terminate()
    try:
        child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()



def guard_parent():
    """End the worker if Task Scheduler forcibly stops the supervisor."""
    parent = os.environ.get("MTG_WATCH_PARENT")
    if not parent:
        return
    import threading
    pid = int(parent)
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            raise RuntimeError("Monitor Windows non disponibile.")
        def wait_parent():
            try:
                kernel.WaitForSingleObject(handle, 0xFFFFFFFF)
            finally:
                kernel.CloseHandle(handle)
            os._exit(0)
        signal.signal(signal.SIGBREAK, signal.default_int_handler)
    else:
        def wait_parent():
            while os.getppid() == pid:
                time.sleep(.5)
            os._exit(0)
    threading.Thread(target=wait_parent, name="monitor-parent", daemon=True).start()


def launch_child(root, data, mode, assets, python=None):
    token = secrets.token_hex(32)
    env = dict(os.environ, MTG_WEB_DIST=str(assets), MTG_WATCH_PARENT=str(os.getpid()), PYTHONUNBUFFERED="1")
    env[TOKEN_ENV] = token
    if python:
        for key in ("PYTHONPATH","PYTHONHOME"):env.pop(key,None)
    if mode == "managed":
        cmd = [str(python or sys.executable), str(root / "server_host.py"), "--data-dir", str(data), "run", "--log", "--worker"]
    else:
        cmd = [str(python or sys.executable), str(root / "web_server.py"), "--lan", "--data-dir", str(data)]
    options = dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else {}
    child = subprocess.Popen(cmd, cwd=root, env=env, **options)
    child.health_token = token
    return child


def read_state(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def supervise(data, mode, root=ROOT, interval=2, git_interval=60):
    from gestione.release_manager import target_commit, stage, merge_healthy, python_path, version, health, activate, state_write, prune_releases
    from gestione.server_host import load_settings
    from gestione.android_release import AndroidBuildSupervisor
    cache = data / "auto-restart" / hashlib.sha256(str(root.resolve()).encode()).hexdigest()[:12]
    cache.mkdir(parents=True, exist_ok=True)
    state_path = cache / "active-release.json"
    state = read_state(state_path)
    android_builder=AndroidBuildSupervisor(data,state_path)
    active = None
    child = None
    failed = None
    retry_at = 0.0
    next_git = 0.0
    port = load_settings(data/"server-config.json").port if mode=="managed" else 8000
    def start(release):
        app=release/"app"
        return launch_child(app,data,mode,app/"web_dist",python_path(release))
    def check(process,release):
        expected = version(release)
        LOG.info("Health check /api/health (versione %s, PID %s, timeout 35s)", expected, process.pid)
        ok = health(process,port,expected)
        LOG.info("Health check: %s", "OK" if ok else "FALLITO")
        return ok
    # Retain active release across daemon restarts. Do not start a failed HEAD.
    saved=state.get("commit","")
    if len(saved)==40 and all(c in "0123456789abcdef" for c in saved):
        candidate=cache/"releases"/saved
        if (candidate/"verified.json").is_file():
            active=candidate
    try:
        if active is not None:
            child=start(active)
            if not check(child,active):
                stop_child(child);child=None
                previous=state.get("previous","")
                if len(previous)==40 and all(c in "0123456789abcdef" for c in previous):
                    fallback=cache/"releases"/previous
                    if (fallback/"verified.json").is_file():
                        child=start(fallback)
                        if check(child,fallback):
                            failed=active.name;retry_at=float("inf")
                            active=fallback;state_write(state_path,{"commit":active.name})
                        else:stop_child(child);child=None
                if child is None:raise RuntimeError("Nessuna release verificata avviabile.")
        while True:
            now=time.monotonic()
            if now>=next_git:
                next_git=now+git_interval
                try:
                    commit=target_commit(root,download=(data/"auto-update.enabled").exists())
                    if commit is None:
                        LOG.warning("Checkout non pulito o cambiato durante il controllo Git; nessuna candidata applicata.")
                    if commit and (active is None or commit!=active.name) and (commit!=failed or now>=retry_at):
                        LOG.info("Verifica candidata %s (release attiva=%s)",commit,active)
                        if active is None:
                            LOG.info("Primo avvio: il server sara disponibile solo dopo tutti i test.")
                        else:
                            LOG.info("La release attiva resta disponibile durante la verifica.")
                        candidate=stage(root,cache,commit)
                        # No activation if user changed branch/checkout during verification.
                        current=target_commit(root,download=False)
                        if current is None:raise RuntimeError("Checkout cambiato durante verifica.")
                        from gestione.release_manager import git_command
                        git_command(root,"merge-base","--is-ancestor",current,commit)
                        previous=active
                        if not (data/"web_auth.json").is_file():
                            run_checked([str(python_path(candidate)),str(candidate/"app"/"web_server.py"),"--data-dir",str(data),"--init-only"],cwd=candidate/"app")
                        if previous is not None and (data/"studio.sqlite3").is_file():
                            from gestione.server_admin import backup
                            LOG.info("Backup pre-rilascio: %s",backup(data,keep=7))
                        LOG.info("Avvio candidata verificata %s.", commit)
                        active,child,ok=activate(active,candidate,child,start,stop_child,check)
                        if ok:
                            state_write(state_path,{"commit":active.name,"previous":previous.name if previous else ""})
                            try:merge_healthy(root,commit)
                            except (OSError,RuntimeError,subprocess.SubprocessError):LOG.warning("Release attiva, checkout Git non aggiornato.",exc_info=True)
                            LOG.info("Release %s attiva e sana.",commit)
                            prune_releases(cache,{active.name,previous.name if previous else "",android_builder.retained_commit()})
                            failed=None
                        else:
                            failed=commit
                            retry_at=time.monotonic()+300 if active is None else float("inf")
                            if active is None:
                                LOG.warning("Nessuna release attiva; nuovo tentativo tra almeno 5 minuti.")
                except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as exc:
                    LOG.error("Candidata non applicata: %s",exc)
                    failed=locals().get("commit");retry_at=time.monotonic()+300
                    LOG.warning("%s Nuovo tentativo tra almeno 5 minuti.",
                                "Release precedente mantenuta." if child is not None and child.poll() is None else "Nessuna release attiva; server non disponibile.")
            if active is not None and child is not None and child.poll() is not None:
                LOG.warning("Server terminato: riavvio release verificata.")
                time.sleep(10);child=start(active)
                if not check(child,active):
                    stop_child(child);child=None
                    saved=read_state(state_path).get("previous","")
                    fallback=cache/"releases"/saved
                    if saved and (fallback/"verified.json").is_file():
                        old=active;active,child,ok=activate(None,fallback,None,start,stop_child,check)
                        if ok:
                            failed=old.name;retry_at=float("inf");state_write(state_path,{"commit":active.name})
                    if child is None:raise RuntimeError("Release attiva non sana dopo il riavvio.")
            try:
                if child is not None and child.poll() is None:android_builder.tick(active)
            except Exception:
                LOG.warning("Verifica APK non riuscita; server web invariato.",exc_info=True)
            time.sleep(interval)
    finally:
        try:android_builder.close()
        finally:stop_child(child)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=data_dir())
    parser.add_argument("--mode", choices=("lan", "managed"), default="lan")
    opts = parser.add_mutually_exclusive_group()
    opts.add_argument("--enable-git", action="store_true")
    opts.add_argument("--disable-git", action="store_true")
    args = parser.parse_args(argv)
    data = args.data_dir.expanduser().resolve()
    data.mkdir(parents=True, exist_ok=True)
    marker = data / "auto-update.enabled"
    if args.enable_git or args.disable_git:
        if args.enable_git:
            marker.touch()
            print("Aggiornamento Git automatico attivato (branch master, solo fast-forward).")
        else:
            marker.unlink(missing_ok=True)
            print("Aggiornamento Git automatico disattivato. I commit locali puliti restano soggetti ai test.")
        return
    logs = data / "server-logs"
    logs.mkdir(exist_ok=True)
    handlers = [RotatingFileHandler(logs / "auto-restart.log", maxBytes=1024**2, backupCount=2, encoding="utf-8")]
    if args.mode == "lan":
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, handlers=handlers, format="%(asctime)s %(levelname)s %(message)s", force=True)
    try:
        supervise(data, args.mode)
    except KeyboardInterrupt:
        LOG.info("Monitor arrestato.")
    except Exception:
        LOG.exception("Monitor terminato per errore.")
        raise


if __name__ == "__main__":
    main()
