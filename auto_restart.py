"""Supervise the Web server, coalescing source changes into one restart."""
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
import subprocess
import sys
import time

from core.runtime import data_dir

ROOT = Path(__file__).resolve().parent
CODE_DIRS = ("core", "desktop", "practice", "services", "shared", "webapp")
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


def sync_git(root):
    """Opt-in, fast-forward only; never reset, stash, switch branches or push."""
    git = find_exe("git")
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="Never")

    def command(*args):
        return run_checked([git, *args], cwd=root, timeout=45, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True).stdout.strip()

    if command("rev-parse", "--show-toplevel").replace("\\", "/").lower() != str(root.resolve()).replace("\\", "/").lower():
        raise RuntimeError("La cartella applicazione non e la radice Git.")
    if command("branch", "--show-current") != "master":
        raise RuntimeError("Aggiornamento automatico consentito solo sul branch master.")
    origin = command("remote", "get-url", "origin").lower().rstrip("/")
    if origin not in {"https://github.com/filippopap/mtg", "https://github.com/filippopap/mtg.git",
                      "git@github.com:filippopap/mtg.git", "ssh://git@github.com/filippopap/mtg.git"}:
        raise RuntimeError("Origin non corrisponde al repository MTG autorizzato.")
    if command("status", "--porcelain", "--untracked-files=no"):
        return False
    command("fetch", "--no-tags", "origin", "master")
    if command("rev-parse", "HEAD") == command("rev-parse", "FETCH_HEAD"):
        return False
    # Re-check after the network round trip to avoid touching concurrent edits.
    if command("status", "--porcelain", "--untracked-files=no"):
        return False
    command("merge", "--ff-only", "FETCH_HEAD")
    return True


def build_frontend(root, cache, source_sig, install=False):
    """Compile outside the checkout; a failed build leaves live assets intact."""
    dest = cache / ("assets-" + source_sig)
    if (dest / "index.html").is_file() and not install:
        return dest
    front = root / "frontend"
    node = find_exe("node")
    cli = front / "node_modules" / "@angular" / "cli" / "bin" / "ng.js"
    if install or not cli.is_file():
        npm = find_exe("npm.cmd" if os.name == "nt" else "npm")
        run_checked([npm, "ci"], cwd=front)
    staging = cache / ("build-" + source_sig)
    shutil.rmtree(staging, ignore_errors=True)
    try:
        run_checked([node, str(cli), "build", "--output-path", str(staging)], cwd=front)
        output = staging if (staging / "index.html").is_file() else staging / "browser"
        if not (output / "index.html").is_file():
            raise RuntimeError("Build Angular priva di index.html.")
        if dest.exists():
            shutil.rmtree(dest)
        output.rename(dest)
        return dest
    finally:
        shutil.rmtree(staging, ignore_errors=True)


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


def launch_child(root, data, mode, assets):
    env = dict(os.environ, MTG_WEB_DIST=str(assets), MTG_WATCH_PARENT=str(os.getpid()), PYTHONUNBUFFERED="1")
    if mode == "managed":
        cmd = [sys.executable, str(root / "server_host.py"), "--data-dir", str(data), "run", "--log", "--worker"]
    else:
        cmd = [sys.executable, str(root / "web_server.py"), "--lan", "--data-dir", str(data)]
    options = dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else {}
    return subprocess.Popen(cmd, cwd=root, env=env, **options)


def read_state(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def supervise(data, mode, root=ROOT, interval=2, git_interval=60):
    cache = data / "auto-restart" / hashlib.sha256(str(root.resolve()).encode()).hexdigest()[:12]
    cache.mkdir(parents=True, exist_ok=True)
    state_path = cache / "state.json"
    old = snapshot(root)
    state = read_state(state_path)
    source = frontend_signature(old, "frontend/")
    bundle = frontend_signature(old, "web_dist/")
    assets = root / "web_dist"
    if state.get("bundle") == bundle:
        built = cache / ("assets-" + source)
        if built.joinpath("index.html").is_file():
            assets = built
        elif state.get("source") and state["source"] != source:
            assets = build_frontend(root, cache, source, install=True)
    if not assets.joinpath("index.html").is_file():
        assets = build_frontend(root, cache, source, install=True)

    def save():
        state_path.write_text(json.dumps({"source": source, "bundle": bundle}), encoding="utf-8")

    save()
    child = None
    candidate = old
    stable_since = time.monotonic()
    next_git = time.monotonic() + git_interval
    retry_at = 0.0
    failed = None
    LOG.info("Monitor attivo (%s); intervallo %ss. Aggiornamento Git: %s", mode, interval,
             "attivo" if (data / "auto-update.enabled").exists() else "disattivato")
    try:
        while True:
            now = time.monotonic()
            if now >= next_git:
                next_git = now + git_interval
                if (data / "auto-update.enabled").exists():
                    try:
                        if sync_git(root):
                            LOG.info("Aggiornamento Git scaricato.")
                    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                        LOG.warning("Git non aggiornato: %s", exc)
            current = snapshot(root)
            if current != candidate:
                candidate = current
                stable_since = now
            changed = changes(old, current)
            if changed and now - stable_since >= interval and (failed != current or now >= retry_at):
                LOG.info("Modifiche rilevate: %s", ", ".join(sorted(changed)))
                new_source = frontend_signature(current, "frontend/")
                new_bundle = frontend_signature(current, "web_dist/")
                new_assets = assets
                try:
                    if new_bundle != bundle and (root / "web_dist" / "index.html").is_file():
                        new_assets = root / "web_dist"
                    elif new_source != source or new_bundle != bundle:
                        new_assets = build_frontend(root, cache, new_source,
                            install=bool(changed & {"frontend/package.json", "frontend/package-lock.json"}))
                    # An edit during compilation must be processed as a new batch.
                    if snapshot(root) != current:
                        continue
                    stop_child(child)
                    child = None
                    if changed & REQUIREMENTS:
                        run_checked([sys.executable, "-m", "pip", "install", "-r", str(root / "requirements.txt"),
                                     "-r", str(root / "requirements-web.txt")], cwd=root)
                    assets, source, bundle = new_assets, new_source, new_bundle
                    old = current
                    save()
                    failed = None
                    retry_at = 0
                    LOG.info("Riavvio applicazione.")
                except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                    LOG.error("Aggiornamento non applicato, riprovo tra 60s: %s", exc)
                    failed, retry_at = current, time.monotonic() + 60
            if child is None and not (failed == current and changed & REQUIREMENTS and now < retry_at):
                child = launch_child(root, data, mode, assets)
            elif child is not None and child.poll() is not None:
                LOG.warning("Server terminato (codice %s): nuovo tentativo tra 10s.", child.returncode)
                time.sleep(10)
                child = None
            time.sleep(interval)
    finally:
        stop_child(child)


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
            print("Aggiornamento Git automatico disattivato. Monitor locale invariato.")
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
