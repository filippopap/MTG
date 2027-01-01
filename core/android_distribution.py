"""Public metadata only. APK bytes and signing material live outside the repository."""
import json
import re
from pathlib import Path

APP_ID = "it.mtgdeckstudio.app"
HASH = re.compile(r"[a-f0-9]{64}")

def version_code(version):
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}", version):
        raise ValueError("Versione Android non valida")
    a,b,c = map(int,version.split("."))
    return a*1000000+b*1000+c

def public_dir(data):
    return Path(data)/"android-release"/"public"

def apk_path(data, digest):
    if not isinstance(digest,str) or not HASH.fullmatch(digest):
        raise ValueError("Hash APK non valido")
    return public_dir(data)/(digest+".apk")

def latest(data):
    try:
        raw=json.loads((public_dir(data)/"latest.json").read_text(encoding="utf-8"))
        digest=raw["sha256"]
        path=apk_path(data,digest)
        if (raw["appId"]!=APP_ID or raw["versionCode"]!=version_code(raw["version"])
            or not re.fullmatch(r"[a-f0-9]{40,64}",raw["commit"])
            or not HASH.fullmatch(raw["certSha256"])
            or type(raw["size"]) is not int or raw["size"]<=0 or path.is_symlink()
            or not path.is_file() or path.stat().st_size!=raw["size"]):
            return None
        return {k:raw[k] for k in ("appId","version","versionCode","commit","sha256","size","certSha256")}
    except (OSError,ValueError,TypeError,KeyError):
        return None
