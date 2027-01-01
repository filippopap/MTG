"""Persistent private server settings and unattended maintenance."""
from __future__ import annotations
import argparse, json, logging, logging.handlers, os, re, sys, tempfile
from pathlib import Path
from dataclasses import dataclass, asdict
from core.runtime import data_dir
from gestione.server_admin import backup, prune_preview

@dataclass(frozen=True)
class ServerSettings:
    profile:str="server-lite"
    port:int=8000
    remote_host:str=""
    def __post_init__(self):
        if self.profile not in ("server-lite","server-performance"):raise ValueError("Profilo server non valido")
        if type(self.port) is not int or not 1<=self.port<=65535:raise ValueError("Porta non valida")
        if self.remote_host and not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*\.ts\.net",self.remote_host):raise ValueError("Nome Tailscale non valido")
    def args(self,root):
        return ["--profile",self.profile,"--data-dir",str(root),"--port",str(self.port)]+(["--https-proxy","--allowed-host",self.remote_host] if self.remote_host else ["--local-http"])
    @property
    def url(self):return "https://"+self.remote_host if self.remote_host else f"http://127.0.0.1:{self.port}"

def load_settings(path):
    if not path.exists():return ServerSettings()
    return ServerSettings(**json.loads(path.read_text(encoding="utf-8-sig")))

def save_settings(path,settings):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix="server-config-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(asdict(settings),f,indent=2)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

class LogStream:
    def __init__(self,logger,level):self.logger=logger;self.level=level
    def write(self,text):
        for line in text.splitlines():
            if line.strip():self.logger.log(self.level,line.rstrip())
        return len(text)
    def flush(self):pass
    def isatty(self):return False

def setup_log(root,name):
    folder=root/"server-logs";folder.mkdir(parents=True,exist_ok=True)
    handler=logging.handlers.RotatingFileHandler(folder/(name+".log"),maxBytes=2*1024**2,backupCount=3,encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO,handlers=[handler],force=True)
    logger=logging.getLogger("mtgstudio")
    sys.stdout=LogStream(logger,logging.INFO);sys.stderr=LogStream(logger,logging.ERROR)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-dir",type=Path,default=data_dir())
    sub=p.add_subparsers(dest="command",required=True)
    c=sub.add_parser("configure");c.add_argument("--profile",choices=("server-lite","server-performance"));c.add_argument("--port",type=int);c.add_argument("--remote-host",default=None)
    sub.add_parser("show");sub.add_parser("init")
    r=sub.add_parser("run");r.add_argument("--log",action="store_true");r.add_argument("--worker",action="store_true",help=argparse.SUPPRESS)
    m=sub.add_parser("maintenance");m.add_argument("--log",action="store_true")
    a=p.parse_args(argv);root=a.data_dir.expanduser().resolve();path=root/"server-config.json"
    cfg=load_settings(path)
    if a.command=="configure":
        cfg=ServerSettings(a.profile or cfg.profile,a.port if a.port is not None else cfg.port,cfg.remote_host if a.remote_host is None else a.remote_host)
        save_settings(path,cfg);print(cfg.url)
    elif a.command=="show":print(json.dumps({**asdict(cfg),"url":cfg.url,"data_dir":str(root)}))
    elif a.command=="maintenance":
        if a.log:setup_log(root,"maintenance")
        if (root/"studio.sqlite3").is_file():print(backup(root,keep=7))
        print(prune_preview(root,max_mb=512 if cfg.profile=="server-lite" else 2048))
    else:
        if a.command=="run" and a.log and not a.worker:
            from gestione.auto_restart import main as watch
            watch(["--mode","managed","--data-dir",str(root)])
            return
        if a.command=="run" and a.log:setup_log(root,"server")
        # Managed server is always private, even with inherited legacy environment.
        os.environ["MTG_ALLOW_GUESTS"]="0";os.environ["MTG_ALLOW_REGISTRATION"]="0"
        os.environ.pop("MTG_ALLOWED_HOSTS",None)
        from webapp.server import main as launch
        launch(cfg.args(root)+(["--init-only"] if a.command=="init" else []))
if __name__=="__main__":main()
