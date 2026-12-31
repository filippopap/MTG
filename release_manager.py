"""Staged, verified releases. Never execute a candidate from the live checkout."""
from __future__ import annotations
import json
import logging
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile

LOG=logging.getLogger("mtg-reload")
ORIGINS={"https://github.com/filippopap/mtg","https://github.com/filippopap/mtg.git","git@github.com:filippopap/mtg","git@github.com:filippopap/mtg.git","ssh://git@github.com/filippopap/mtg.git"}

def git_command(root,*args):
    from auto_restart import find_exe,run_checked
    return run_checked([find_exe("git"),*args],cwd=root,timeout=90,env=dict(os.environ,GIT_TERMINAL_PROMPT="0",GCM_INTERACTIVE="Never"),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True).stdout.strip()

def target_commit(root,download=False):
    """Only clean master and its fast-forward origin/master. Never merge before health."""
    if Path(git_command(root,"rev-parse","--show-toplevel")).resolve()!=root.resolve():
        raise RuntimeError("La cartella non è la radice Git.")
    if git_command(root,"branch","--show-current")!="master":raise RuntimeError("Solo branch master.")
    if git_command(root,"status","--porcelain","--untracked-files=no"):return None
    local=git_command(root,"rev-parse","HEAD")
    if not download:return local
    if git_command(root,"remote","get-url","origin").lower().rstrip("/") not in ORIGINS:
        raise RuntimeError("Origin MTG non autorizzato.")
    git_command(root,"fetch","--no-tags","origin","master")
    target=git_command(root,"rev-parse","FETCH_HEAD")
    git_command(root,"merge-base","--is-ancestor",local,target)
    if git_command(root,"status","--porcelain","--untracked-files=no") or git_command(root,"rev-parse","HEAD")!=local:return None
    return target

def python_path(release):
    return release/"venv"/("Scripts/python.exe" if os.name=="nt" else "bin/python")

def version(release):
    return runpy.run_path(str(release/"app"/"core"/"version.py"))["VERSION"]

def state_write(path, data):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data),encoding="utf-8")
    os.replace(tmp,path)

def stage(root, cache, commit):
    """Git archive pinned to SHA, isolated virtualenv and npm install. Gate every SHA."""
    from auto_restart import run_checked
    if not re.fullmatch(r"[0-9a-f]{40,64}",commit):raise ValueError("Commit non valido.")
    release=cache/"releases"/commit
    if (release/"verified.json").is_file() and python_path(release).is_file() and (release/"app"/"web_dist"/"index.html").is_file():
        return release
    shutil.rmtree(release,ignore_errors=True)
    release.mkdir(parents=True)
    try:
        archive=release/"source.zip";app=release/"app";app.mkdir()
        git_command(root,"archive","--format=zip","--output="+str(archive),commit)
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                dest=(app/info.filename).resolve()
                if not dest.is_relative_to(app.resolve()):raise ValueError("Percorso archivio non valido.")
            z.extractall(app)
        archive.unlink()
        env=dict(os.environ)
        for key in ("PYTHONPATH","PYTHONHOME","MTG_WATCH_PARENT","MTG_WEB_DIST"):env.pop(key,None)
        run_checked([sys.executable,"-m","venv",str(release/"venv")],cwd=app,env=env)
        py=str(python_path(release))
        # Verification may not use live data or assets. Output goes to release log.
        with (release/"verify.log").open("w",encoding="utf-8") as log:
            run_checked([py,"-m","pip","install","-r","requirements.txt","-r","requirements-web.txt","playwright"],cwd=app,timeout=900,env=env,stdout=log,stderr=subprocess.STDOUT)
            run_checked([py,"verify_release.py"],cwd=app,timeout=1800,env=env,stdout=log,stderr=subprocess.STDOUT)
        shutil.rmtree(app/"frontend"/"node_modules",ignore_errors=True)
        shutil.rmtree(app/"frontend"/".angular",ignore_errors=True)
        state_write(release/"verified.json",{"commit":commit,"version":version(release)})
        return release
    except Exception:
        LOG.error("Commit %s respinto; verifica %s",commit,release/"verify.log")
        shutil.rmtree(release/"venv",ignore_errors=True)
        shutil.rmtree(release/"app",ignore_errors=True)
        raise

def prune_releases(cache, keep):
    """Retain the active and previous healthy versions; preserve verification logs."""
    for p in (cache/"releases").iterdir():
        if p.name not in keep and (p/"verified.json").is_file():
            shutil.rmtree(p/"venv",ignore_errors=True)
            shutil.rmtree(p/"app",ignore_errors=True)
            (p/"verified.json").unlink(missing_ok=True)

def merge_healthy(root,commit):
    if git_command(root,"status","--porcelain","--untracked-files=no"):return
    if git_command(root,"branch","--show-current")!="master":return
    git_command(root,"merge","--ff-only",commit)

def health(child, port, expected, timeout=35):
    """No proxy (LAN loopback), expect exact version and process PID."""
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        if child.poll() is not None:return False
        try:
            with opener.open(f"http://127.0.0.1:{port}/api/health",timeout=2) as response:
                out=json.load(response)
            if out.get("status")=="ok" and out.get("version")==expected and out.get("pid")==child.pid:return True
        except (OSError,ValueError):pass
        time.sleep(.5)
    return False

def activate(previous,candidate,child,start,stop,check):
    """A failed health check always restarts the previous verified release."""
    stop(child)
    child=None
    try:
        child=start(candidate)
        if check(child,candidate):return candidate,child,True
    except Exception:LOG.exception("Errore di avvio della candidata")
    stop(child)
    LOG.error("Health check fallito: rollback a %s",previous)
    if previous is not None:
        child=start(previous)
        if not check(child,previous):
            stop(child)
            raise RuntimeError("Anche il rollback non supera health check.")
    return previous,child,False
