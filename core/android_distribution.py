"""Public metadata only. APK bytes and signing material live outside the repository."""
import ipaddress
import json
import re
import time
from pathlib import Path
from io import BytesIO
from urllib.parse import urlsplit

APP_ID = "it.mtgdeckstudio.app"
HASH = re.compile(r"[a-f0-9]{64}")

def version_code(version):
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}", version):
        raise ValueError("Versione Android non valida")
    a,b,c = map(int,version.split("."))
    return a*1000000+b*1000+c

def android_version(app_root):
    """The native package version is independent of the web release."""
    raw=json.loads((Path(app_root)/"mobile/android/package.json").read_text(encoding="utf-8"))
    value=raw["version"]
    version_code(value)
    return value


def build_status(data, app_root):
    """Only non-sensitive build state for the authenticated server status."""
    data=Path(data)
    installed=latest(data)
    try: target=android_version(app_root)
    except (OSError,ValueError,TypeError,KeyError):target=None
    try:
        job=json.loads((data/"android-release/status.json").read_text(encoding="utf-8"))
        if not isinstance(job,dict):job={}
    except (OSError,ValueError):job={}
    enabled=(data/"android-build.enabled").is_file()
    state=job.get("state")
    if not enabled: state="disabled"
    elif installed and target and installed["versionCode"]>=version_code(target):state="ready"
    elif state not in ("queued","building","failed","cancelled") or job.get("version")!=target:state="queued"
    updated=job.get("updated")
    if state in ("queued","building") and isinstance(updated,(int,float)) and time.time()-updated>180:
        state="interrupted"
    started=job.get("started")
    finished=job.get("finished")
    elapsed=None
    if isinstance(started,(int,float)) and started>0:
        end=finished if isinstance(finished,(int,float)) and finished>=started else updated if state=="interrupted" else time.time()
        elapsed=max(0,round(end-started))
    return {"enabled":enabled,"state":state,"targetVersion":target,
            "publishedVersion":installed["version"] if installed else None,
            "phase":job.get("phase","") if state=="building" else "",
            "elapsedSeconds":elapsed if job.get("version")==target else None}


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


INSTALL_PATH = "/api/android/install"

def phone_origin(value):
    """Accept only a network origin, never a loopback URL or credentials."""
    if not isinstance(value, str) or len(value)>512 or any(c.isspace() or c=="\\" for c in value.strip()):
        raise ValueError("Indirizzo server non valido.")
    parsed=urlsplit(value.strip())
    if (parsed.scheme not in ("http","https") or not parsed.hostname or parsed.username is not None
        or parsed.password is not None or parsed.path not in ("","/") or parsed.query or parsed.fragment):
        raise ValueError("Inserisci solo l'indirizzo HTTP o HTTPS del server.")
    host=parsed.hostname.lower().rstrip(".")
    try:
        ip=ipaddress.ip_address(host)
    except ValueError:
        if host=="localhost" or host.endswith(".localhost") or not re.fullmatch(r"[a-z0-9][a-z0-9.-]*",host):
            raise ValueError("Usa un indirizzo raggiungibile dal telefono, non localhost.")
    else:
        if ip.is_loopback or ip.is_unspecified or ip.is_link_local or (getattr(ip,"ipv4_mapped",None) and ip.ipv4_mapped.is_loopback):
            raise ValueError("Usa un indirizzo raggiungibile dal telefono, non localhost.")
    if parsed.port is not None and not 1<=parsed.port<=65535:
        raise ValueError("Porta non valida.")
    return parsed.scheme+"://"+parsed.netloc

def configured_phone_origin(data):
    """A managed Tailscale hostname, if configured; never expose other settings."""
    try:
        raw=json.loads((Path(data)/"server-config.json").read_text(encoding="utf-8-sig"))
        host=raw.get("remote_host","")
        if isinstance(host,str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*\.ts\.net",host):
            return phone_origin("https://"+host)
    except (OSError,ValueError,TypeError,AttributeError):pass
    return ""

def qr_png(origin):
    """Locally generated, lossless QR with a four-module quiet zone."""
    import qrcode
    qr=qrcode.QRCode(box_size=6,border=4)
    qr.add_data(phone_origin(origin)+INSTALL_PATH)
    qr.make(fit=True)
    stream=BytesIO()
    qr.make_image(fill_color="black",back_color="white").save(stream,format="PNG")
    stream.seek(0)
    return stream
