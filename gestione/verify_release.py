"""One fail-closed verification command for GitHub Actions and staged releases."""
from pathlib import Path
import os
import shutil
import signal
import sys
import tempfile
import time
from gestione.release_process import run_logged

ROOT = Path(__file__).resolve().parents[1]


def configure_utf8_output():
    """Angular emits Unicode progress markers even on Windows CI pipes."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")


def verify(root=ROOT):
    if (root / ".git").exists():
        raise RuntimeError("La build e riservata alla release isolata del supervisore; usa gestione.check_sources per il checkout.")
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise RuntimeError("Node.js/npm richiesti per la verifica.")
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="mtg-tests-") as data:
        env = dict(os.environ, MTG_DATA_DIR=data, PYTHONUNBUFFERED="1",
                   PYTHONIOENCODING="utf-8")
        for key in ("MTG_WEB_DIST", "MTG_WATCH_PARENT", "MTG_ALLOWED_HOSTS", "MTG_AUTO_BRACKET", "MTG_HEALTH_TOKEN"):
            env.pop(key, None)
        steps = [
            ("Installazione Angular (npm ci)", (npm, "ci", "--prefer-offline"), root/"frontend", 900),
            ("Test frontend", (npm, "test"), root/"frontend", 300),
            ("Typecheck TypeScript", (npm, "run", "typecheck"), root/"frontend", 300),
            ("Build Angular", (npm, "run", "build"), root/"frontend", 900),
            ("Test Python", (sys.executable, "-m", "unittest", "discover", "-s", "tests"), root, 900),
        ]
        if not env.get("CHROMIUM_PATH") and not shutil.which("chromium"):
            steps.append(("Installazione Chromium", (sys.executable, "-m", "playwright", "install", "chromium"), root, 900))
        for name, test in (("Chromium Router", "test_angular_router_browser.py"),
                           ("Chromium Editor", "test_editor_features_browser.py")):
            steps.append((name, (sys.executable, str(root/"tests"/test)), root, 300))
        for index, (label, args, cwd, timeout) in enumerate(steps, 1):
            run_logged(args, label=f"[{index}/{len(steps)}] {label}", cwd=cwd,
                       env=env, timeout=timeout, emit=lambda line: print(line, flush=True))
    print(f"VERIFICATION PASSED ({time.monotonic()-started:.1f}s totali)", flush=True)


def main():
    # On POSIX a cancelled outer supervisor lets this process clean up its own step.
    def cancel(signum, frame):
        raise KeyboardInterrupt
    if os.name != "nt":
        signal.signal(signal.SIGTERM, cancel)
    configure_utf8_output()
    verify()


if __name__ == "__main__":
    main()
