"""Canonical Android/offline source identity, shared by release worker and CI.

The native app only exposes AndroidHome and Life Counter; online deck features
are opened from the server. Exclude web version-only metadata and generated
outputs. Update this inventory when introducing new shared offline dependencies.
"""
from __future__ import annotations
import hashlib
import json
import os
import re
from pathlib import Path

PREFIXES = (
    "frontend/src/app/features/life-counter/",
    "frontend/src/app/features/android-home/",
    "frontend/public/icons/",
)
FILES = frozenset({
    "frontend/src/main.ts", "frontend/src/index.html",
    "frontend/src/styles.css", "frontend/src/styles/01-base.css",
    "frontend/src/styles/11-responsive-windows.css",
    "frontend/src/styles/02-layout-and-editor.css",
    "frontend/src/styles/04-card-list.css",
    "frontend/src/app/core/config/version.ts",
    "frontend/src/app/core/services/life-counter.service.ts",
    "frontend/src/app/core/services/life-device.service.ts",
    "frontend/src/app/core/services/life-context.ts",
    "frontend/src/app/core/services/pwa.service.ts",
    "frontend/src/app/core/services/native-studio.ts",
    "frontend/src/app/core/services/android-updates.ts",
    "frontend/src/app/shared/utils/http-utils.ts",
    "frontend/public/studio-worker.js", "frontend/public/manifest.webmanifest",
    "frontend/angular.json", "frontend/tsconfig.json", "frontend/tsconfig.app.json",
    "frontend/package.json", "frontend/package-lock.json",
    "mobile/android/package.json", "mobile/android/package-lock.json",
    "mobile/android/capacitor.config.json", "mobile/android/prepare.cjs",
})

def native_source(path):
    if not path.startswith("mobile/android/"):return False
    top=path[len("mobile/android/"):].split("/")[0]
    return top not in ("android","www","node_modules","README.md") and not top.startswith(".www-")

def relevant(path):
    return path in FILES or path.startswith(PREFIXES) or native_source(path)

def canonical(path, content):
    # git checkouts on Windows may convert LF to CRLF, including verified archives.
    if path.endswith((".ts",".html",".css",".js",".cjs",".java",".xml",".svg",".json",".webmanifest",".properties",".gradle")):
        content=content.replace(b"\r\n",b"\n")
    if path in ("frontend/package.json","frontend/package-lock.json"):
        obj=json.loads(content)
        obj.pop("version",None)
        obj.get("packages",{}).get("",{}).pop("version",None)
        return json.dumps(obj,sort_keys=True,separators=(",",":")).encode()
    # These mixed web styles also contain the shared offline shell rules.
    # Hash only their offline selectors; unrelated editor/card-list styles do not rebuild APK.
    shared_styles={
        "frontend/src/styles/02-layout-and-editor.css":b".studio-main.expanded",
        "frontend/src/styles/04-card-list.css":b".app-version",
    }
    if path in shared_styles:
        content=b"\n".join(line for line in content.splitlines() if shared_styles[path] in line)
    if path=="frontend/src/app/core/config/version.ts":
        # Only the web version is irrelevant. Android version remains significant.
        content=re.sub(rb'(?m)^export const VERSION\s*=\s*["\'][^"\']+["\'];?',b'export const VERSION = "web";',content)
    return content

def fingerprint(paths, read):
    digest=hashlib.sha256()
    for path in sorted(p for p in paths if relevant(p)):
        content=canonical(path,read(path))
        digest.update(path.encode()+b"\0"+hashlib.sha256(content).digest())
    return digest.hexdigest()

def source_fingerprint(root):
    root=Path(root)
    paths={p for p in FILES if (root/p).is_file()}
    for prefix in PREFIXES:
        folder=root/prefix
        if folder.is_dir():
            paths.update(p.relative_to(root).as_posix() for p in folder.rglob("*") if p.is_file())
    native=root/"mobile/android"
    for folder,dirs,files in os.walk(native):
        dirs[:]=[d for d in dirs if native_source((Path(folder)/d).relative_to(root).as_posix())]
        paths.update((Path(folder)/f).relative_to(root).as_posix() for f in files if native_source((Path(folder)/f).relative_to(root).as_posix()))
    return fingerprint(paths,lambda p:(root/p).read_bytes())
