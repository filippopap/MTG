"""Configure the private SMTP mailbox on the server, never in the repository."""
import argparse,getpass,json,os,tempfile
from pathlib import Path
from core.runtime import data_dir
from services.bug_reports import CONFIG,valid_email,read_config,smtp_login

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir",type=Path,default=data_dir())
    parser.add_argument("--disable",action="store_true")
    args=parser.parse_args();data=args.data_dir.resolve()
    if args.disable:
        (data/CONFIG).unlink(missing_ok=True);print("Segnalazioni email disattivate.");return
    old=read_config(data)
    address=input("Indirizzo Gmail che ricevera le segnalazioni"+(" [Invio = conserva]" if old else "")+": ").strip() or (old or {}).get("email","")
    if not valid_email(address) or not address.lower().endswith("@gmail.com"):
        raise SystemExit("Inserisci un indirizzo Gmail valido.")
    password=getpass.getpass("Password per app Google (16 caratteri, non la password dell'account): ").replace(" ","")
    if len(password)!=16 or not password.isascii() or not password.isalnum():raise SystemExit("Password per app non valida.")
    cfg={"email":address,"password":password}
    try:
        with smtp_login(cfg):pass
    except Exception:raise SystemExit("Accesso SMTP non riuscito. Controlla rete, 2FA e password per app.") from None
    data.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".bug-mail-",dir=data)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as file:json.dump(cfg,file);file.flush();os.fsync(file.fileno())
        os.replace(tmp,data/CONFIG)
    finally:Path(tmp).unlink(missing_ok=True)
    print("SMTP verificato. Configurazione privata salvata. Nessuna email di test inviata.")

if __name__=="__main__":main()
