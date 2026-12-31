"""One fail-closed verification command for GitHub Actions and staged releases."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parent

def verify(root=ROOT):
    npm=shutil.which("npm.cmd" if os.name=="nt" else "npm")
    if not npm:raise RuntimeError("Node.js/npm richiesti per la verifica.")
    with tempfile.TemporaryDirectory(prefix="mtg-tests-") as data:
        env=dict(os.environ, MTG_DATA_DIR=data, PYTHONUNBUFFERED="1")
        for key in ("MTG_WEB_DIST","MTG_WATCH_PARENT","MTG_ALLOWED_HOSTS","MTG_AUTO_BRACKET"):
            env.pop(key,None)
        def run(*args,cwd=root):
            print("VERIFY:",*args,flush=True)
            subprocess.run(args,cwd=cwd,env=env,check=True,timeout=900)
        run(npm,"ci",cwd=root/"frontend")
        run(npm,"test",cwd=root/"frontend")
        run(npm,"run","typecheck",cwd=root/"frontend")
        run(npm,"run","build",cwd=root/"frontend")
        run(sys.executable,"-m","unittest","discover","-s","tests")
        if not env.get("CHROMIUM_PATH") and not shutil.which("chromium"):
            run(sys.executable,"-m","playwright","install","chromium")
        for test in ("test_angular_router_browser.py","test_editor_features_browser.py"):
            run(sys.executable,str(root/"tests"/test))
    print("VERIFICATION PASSED",flush=True)

if __name__=="__main__":
    verify()
