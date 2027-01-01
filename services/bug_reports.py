"""Privacy-preserving, bounded bug reporting over authenticated Gmail SMTP."""
import base64, binascii, io, json, re, smtplib, ssl, threading, time
from collections import deque
from email.message import EmailMessage
from pathlib import Path
from core.version import VERSION

CONFIG="bug-mail.json"
MAX_IMAGE=3*1024*1024
EMAIL=re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}")

def valid_email(value):
    return isinstance(value,str) and len(value)<=254 and EMAIL.fullmatch(value) is not None

def read_config(data):
    try:
        cfg=json.loads((Path(data)/CONFIG).read_text(encoding="utf-8"))
        if valid_email(cfg["email"]) and isinstance(cfg["password"],str) and len(cfg["password"])==16:
            return cfg
    except (OSError,ValueError,TypeError,KeyError):pass
    return None

def smtp_login(cfg):
    smtp=smtplib.SMTP_SSL("smtp.gmail.com",465,context=ssl.create_default_context(),timeout=12)
    try:smtp.login(cfg["email"],cfg["password"])
    except BaseException:smtp.close();raise
    return smtp

def prepare_image(value):
    from PIL import Image, UnidentifiedImageError
    if not value:return None
    if not isinstance(value,str) or len(value)>4*MAX_IMAGE//3+128:
        raise ValueError("Immagine troppo grande (massimo 3 MB).")
    m=re.fullmatch(r"data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)",value)
    if not m:raise ValueError("Usa una immagine PNG, JPEG o WebP.")
    try:
        raw=base64.b64decode(m[2],validate=True)
        if len(raw)>MAX_IMAGE:raise ValueError("Immagine troppo grande (massimo 3 MB).")
        with Image.open(io.BytesIO(raw)) as image:
            if image.format!={"png":"PNG","jpeg":"JPEG","webp":"WEBP"}[m[1]] or image.width*image.height>16_000_000 or getattr(image,"n_frames",1)!=1:
                raise ValueError("Immagine non valida o troppo grande.")
            # Strip metadata and hostile payloads by re-encoding a bounded image.
            image.thumbnail((1600,1600))
            output=io.BytesIO();image.convert("RGB").save(output,format="JPEG",quality=88)
            return output.getvalue()
    except (OSError,UnidentifiedImageError,binascii.Error,Image.DecompressionBombError):
        raise ValueError("Immagine non valida.") from None

def prepare_report(payload):
    if not isinstance(payload,dict):raise ValueError("Segnalazione non valida.")
    title=payload.get("title","");description=payload.get("description","");reply=payload.get("reply","")
    if not isinstance(title,str) or not 1<=len(title.strip())<=120 or any(c in title for c in "\r\n"):
        raise ValueError("Inserisci un titolo di massimo 120 caratteri.")
    if not isinstance(description,str) or not 10<=len(description.strip())<=5000:
        raise ValueError("Descrivi il problema (10–5000 caratteri).")
    if reply and not valid_email(reply):raise ValueError("Indirizzo di risposta non valido.")
    return title.strip(),description.strip(),reply,prepare_image(payload.get("image"))

def deliver(cfg,report):
    title,description,reply,image=report
    msg=EmailMessage()
    msg["From"]=cfg["email"];msg["To"]=cfg["email"]
    msg["Subject"]="[MTG Deck Studio] "+title
    if reply:msg["Reply-To"]=reply
    msg.set_content(f"Versione server: {VERSION}\n\n{description}")
    if image:msg.add_attachment(image,maintype="image",subtype="jpeg",filename="screenshot.jpg")
    with smtp_login(cfg) as smtp:
        smtp.send_message(msg,to_addrs=[cfg["email"]],from_addr=cfg["email"])

class ReportLimiter:
    """Bounded global and per-client rate, plus at most two SMTP requests in flight."""
    def __init__(self):
        self.lock=threading.Lock();self.events=deque();self.slots=threading.BoundedSemaphore(2)
    def acquire(self,client):
        now=time.monotonic()
        with self.lock:
            while self.events and self.events[0][0]<now-3600:self.events.popleft()
            if len(self.events)>=15 or sum(ip==client and ts>=now-600 for ts,ip in self.events)>=3:return False
            if not self.slots.acquire(blocking=False):return False
            self.events.append((now,client));return True
    def release(self):self.slots.release()
