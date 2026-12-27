"""Private server backup, restore and cache maintenance (no third-party dependencies)."""
from __future__ import annotations
import argparse, datetime, json, os, shutil, sqlite3, tempfile, time, zipfile
from pathlib import Path
from contextlib import closing
from core.runtime import data_dir

def snapshot_db(source:Path,destination:Path):
    if not source.is_file():raise FileNotFoundError(source)
    # sqlite3.Connection's context manager commits/rolls back but does not close.
    # Windows refuses to delete or replace files with open SQLite handles.
    with closing(sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True,timeout=60)) as src, closing(sqlite3.connect(destination)) as dst:
        src.backup(dst,pages=128,sleep=.1)
        if dst.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Database non integro.")
        tables={r[0] for r in dst.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"decks","cards","entries","meta"}<=tables:raise ValueError("Non è un database MTG Deck Studio.")
    os.chmod(destination,0o600)

def backup(root:Path,keep=7,out=None):
    root=root.resolve();directory=Path(out).resolve() if out else root/"backups";directory.mkdir(parents=True,exist_ok=True)
    name="mtg-backup-"+datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")+".zip"
    target=directory/name
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        tmp=Path(tmp);db=tmp/"studio.sqlite3";snapshot_db(root/"studio.sqlite3",db)
        archive=tmp/"backup.zip"
        with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED,compresslevel=1) as z:
            z.write(db,db.name)
            auth=root/"web_auth.json"
            if auth.is_file():z.write(auth,auth.name)
        os.chmod(archive,0o600);os.replace(archive,target)
    if keep>0:
        for old in sorted(directory.glob("mtg-backup-*.zip"),reverse=True)[keep:]:old.unlink()
    return target

def restore(root:Path,source:Path,replace=False,restore_auth=False):
    """Call only with all processes using the destination database stopped."""
    root.mkdir(parents=True,exist_ok=True);target=root/"studio.sqlite3"
    if target.exists() and not replace:raise FileExistsError("Database esistente: usa --replace solo a servizio fermo.")
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        tmp=Path(tmp);auth=None
        if zipfile.is_zipfile(source):
            with zipfile.ZipFile(source) as z:
                if "studio.sqlite3" not in z.namelist():raise ValueError("Backup privo di database.")
                raw=tmp/"raw.sqlite3"
                with z.open("studio.sqlite3") as a,raw.open("wb") as b:shutil.copyfileobj(a,b)
                if restore_auth and "web_auth.json" in z.namelist():
                    if z.getinfo("web_auth.json").file_size>65536:raise ValueError("Credenziali non valide.")
                    auth=json.loads(z.read("web_auth.json"))
                    if len(bytes.fromhex(auth["salt"]))!=16 or len(bytes.fromhex(auth["hash"]))!=32:raise ValueError("Credenziali non valide.")
        else:raw=source
        validated=tmp/"studio.sqlite3";snapshot_db(raw,validated)
        if target.exists():backup(root,keep=0)
        # Destination must be stopped; these files belong to the old DB.
        for suffix in ("-wal","-shm"):Path(str(target)+suffix).unlink(missing_ok=True)
        os.replace(validated,target)
        if auth is not None:
            auth_tmp=tmp/"web_auth.json";auth_tmp.write_text(json.dumps(auth),encoding="utf-8");os.chmod(auth_tmp,0o600);os.replace(auth_tmp,root/"web_auth.json")
    return target

def prune_preview(root:Path,max_mb=512,now=None):
    """Soft disk quota: evict oldest inactive preview files only."""
    now=time.time() if now is None else now
    entries=[];total=0
    for p in (root/"preview_cache").glob("*"):
        if p.is_symlink() or not p.is_file() or p.suffix not in (".png",".jpg",".json") or not p.name.startswith(("img_","commander_","meta_","rules_")):continue
        try:st=p.stat()
        except OSError:continue
        total+=st.st_size;entries.append((st.st_mtime,st.st_size,p))
    removed=0
    for at,size,p in sorted(entries):
        if total<=max_mb*1024**2:break
        if now-at<3600:continue
        try:p.unlink();total-=size;removed+=1
        except OSError:pass
    return {"remaining_mb":round(total/1024**2,1),"removed":removed}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir",type=Path,default=data_dir())
    subs=parser.add_subparsers(dest="command",required=True)
    b=subs.add_parser("backup");b.add_argument("--keep",type=int,default=7);b.add_argument("--out",type=Path)
    r=subs.add_parser("restore");r.add_argument("source",type=Path);r.add_argument("--replace",action="store_true");r.add_argument("--restore-auth",action="store_true");r.add_argument("--confirm-stopped",action="store_true",required=True)
    c=subs.add_parser("prune-cache");c.add_argument("--max-mb",type=int,default=512)
    args=parser.parse_args()
    if args.command=="backup":
        if args.keep<0:parser.error("--keep deve essere >=0")
        print(backup(args.data_dir,args.keep,args.out))
    elif args.command=="restore":print(restore(args.data_dir,args.source,args.replace,args.restore_auth))
    else:
        if args.max_mb<0:parser.error("--max-mb deve essere >=0")
        print(json.dumps(prune_preview(args.data_dir,args.max_mb)))
if __name__=="__main__":main()
