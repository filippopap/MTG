"""Staged, verified releases. Never execute a candidate from the live checkout."""
from __future__ import annotations
import json
import logging
import os
from pathlib import Path
import re
import secrets
import runpy
import shutil
import subprocess
import sys
import time
import urllib.request
import urllib.error
import zipfile
from gestione.release_process import run_logged
from core.health_identity import TOKEN_ENV, CHALLENGE_HEADER, PROOF_HEADER, matches

LOG=logging.getLogger("mtg-reload")
ORIGINS={"https://github.com/filippopap/mtg","https://github.com/filippopap/mtg.git","git@github.com:filippopap/mtg","git@github.com:filippopap/mtg.git","ssh://git@github.com/filippopap/mtg.git"}

def git_command(root,*args):
    from gestione.auto_restart import find_exe,run_checked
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

def dependency_env(cache):
    """Share download caches, never installed packages or build results."""
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8",
               PIP_NO_INPUT="1", PIP_DISABLE_PIP_VERSION_CHECK="1")
    for key in ("PYTHONPATH", "PYTHONHOME", "MTG_WATCH_PARENT", "MTG_WEB_DIST", TOKEN_ENV):
        env.pop(key, None)
    downloads = cache/"downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    env.setdefault("PIP_CACHE_DIR", str(downloads/"pip"))
    # Windows normalizes os.environ keys to uppercase. npm accepts either
    # spelling, but a plain dict is case-sensitive and duplicate keys would
    # be ambiguous when passed back to CreateProcess.
    npm_cache = env.get("npm_config_cache")
    for key in list(env):
        if key.casefold() == "npm_config_cache":
            value = env.pop(key)
            if npm_cache is None:
                npm_cache = value
    env["npm_config_cache"] = npm_cache if npm_cache is not None else str(downloads/"npm")
    # Playwright already shares its versioned browser downloads per user.
    return env


def stage(root, cache, commit):
    """Git archive pinned to SHA, isolated virtualenv and npm install. Gate every SHA."""
    if not re.fullmatch(r"[0-9a-f]{40,64}", commit):
        raise ValueError("Commit non valido.")
    release = cache/"releases"/commit
    if (release/"verified.json").is_file() and python_path(release).is_file() and (release/"app"/"web_dist"/"index.html").is_file():
        LOG.info("Release %s gia verificata: riuso artefatti della stessa SHA.", commit)
        return release
    release.mkdir(parents=True, exist_ok=True)
    log_path = release/"verify.log"
    if log_path.is_file():
        os.replace(log_path, release/"verify.previous.log")
    for folder in ("app", "venv"):
        path = release/folder
        if path.exists():
            shutil.rmtree(path)
    for name in ("source.zip", "verified.json"):
        (release/name).unlink(missing_ok=True)
    started = time.monotonic()
    LOG.info("Log completo: %s", log_path)
    try:
        with log_path.open("w", encoding="utf-8") as log:
            def emit(line):
                log.write(line + "\n")
                log.flush()
                LOG.info("%s", line)
            try:
                archive = release/"source.zip"
                app = release/"app"
                app.mkdir()
                emit("INIZIO Estrazione commit " + commit)
                git_command(root, "archive", "--format=zip", "--output="+str(archive), commit)
                with zipfile.ZipFile(archive) as z:
                    for info in z.infolist():
                        dest = (app/info.filename).resolve()
                        if not dest.is_relative_to(app.resolve()):
                            raise ValueError("Percorso archivio non valido.")
                    z.extractall(app)
                archive.unlink()
                emit("OK Estrazione commit")
                env = dependency_env(cache)
                emit("Cache download pip: " + env["PIP_CACHE_DIR"])
                emit("Cache download npm: " + env["npm_config_cache"])
                run_logged([sys.executable, "-m", "venv", str(release/"venv")],
                           label="Creazione ambiente Python isolato", cwd=app, env=env, timeout=600, emit=emit)
                py = str(python_path(release))
                run_logged([py, "-m", "pip", "install", "--progress-bar", "off",
                            "-r", "requirements.txt", "-r", "requirements-web.txt", "playwright"],
                           label="Installazione dipendenze Python", cwd=app, env=env, timeout=900, emit=emit)
                run_logged([py, "verify_release.py"], label="Verifica completa",
                           cwd=app, env=env, timeout=6000, emit=emit)
                shutil.rmtree(app/"frontend"/"node_modules", ignore_errors=True)
                shutil.rmtree(app/"frontend"/".angular", ignore_errors=True)
                state_write(release/"verified.json", {"commit":commit, "version":version(release)})
                emit(f"VERIFICA COMPLETATA: {time.monotonic()-started:.1f}s totali")
            except BaseException as exc:
                emit(f"VERIFICA INTERROTTA: {type(exc).__name__}: {exc}")
                raise
        return release
    except BaseException:
        LOG.error("Commit %s respinto; verifica %s", commit, log_path)
        shutil.rmtree(release/"venv", ignore_errors=True)
        shutil.rmtree(release/"app", ignore_errors=True)
        (release/"verified.json").unlink(missing_ok=True)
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
    """Check DB/assets, version and worker identity without trusting a venv launcher PID."""
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    until=time.monotonic()+timeout
    token=getattr(child, "health_token", None)
    previous_reason=None
    while time.monotonic()<until:
        exit_code=child.poll()
        if exit_code is not None:
            LOG.error("Health check: processo PID %s terminato con codice %s.",child.pid,exit_code)
            return False
        challenge=secrets.token_hex(32)
        request=urllib.request.Request(f"http://127.0.0.1:{port}/api/health",
                                      headers={CHALLENGE_HEADER:challenge})
        try:
            with opener.open(request,timeout=2) as response:
                out=json.load(response)
                verified=matches(token,challenge,response.headers.get(PROOF_HEADER))
            if not isinstance(out,dict):
                reason="Risposta JSON non valida."
            elif out.get("status")!="ok":
                reason="Stato server diverso da ok."
            elif out.get("version")!=expected:
                reason=f"Versione inattesa: {out.get('version')!r} (attesa {expected})."
            elif type(out.get("pid")) is not int or out["pid"]<1:
                reason="PID non valido nella risposta."
            elif verified or out["pid"]==child.pid:
                if child.poll() is None:
                    LOG.info("Health check confermato: PID worker %s, PID avvio %s.",out["pid"],child.pid)
                    return True
                reason="Il processo di avvio è terminato durante il controllo."
            else:
                reason=f"Identità non confermata: PID worker {out['pid']}, PID avvio {child.pid}."
        except urllib.error.HTTPError as exc:
            reason=f"HTTP {exc.code} da /api/health."
        except (OSError,ValueError) as exc:
            reason=f"{type(exc).__name__}: {exc}"
        if reason!=previous_reason:
            LOG.info("Health check in attesa: %s",reason)
            previous_reason=reason
        time.sleep(.5)
    LOG.error("Health check scaduto dopo %ss: %s",timeout,previous_reason)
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
    child=None
    if previous is None:
        LOG.error("Health check fallito: nessuna release precedente disponibile.")
        return None,None,False
    LOG.error("Health check fallito: rollback a %s",previous)
    if previous is not None:
        child=start(previous)
        if not check(child,previous):
            stop(child)
            raise RuntimeError("Anche il rollback non supera health check.")
    return previous,child,False
