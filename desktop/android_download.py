"""Desktop dialog for the server-published Android APK; no local APK build."""
import base64
import json
import tkinter as tk
from tkinter import ttk
from urllib.request import urlopen
from core.android_distribution import APP_ID, HASH, INSTALL_PATH, configured_phone_origin, phone_origin, qr_png, version_code

def available_release(origin):
    with urlopen(origin+"/api/android/latest",timeout=8) as response:
        payload=json.loads(response.read(16385))
    if not isinstance(payload,dict) or not payload.get("available"):
        return None
    if (payload.get("appId")!=APP_ID or not isinstance(payload.get("sha256"),str)
        or not HASH.fullmatch(payload["sha256"]) or payload.get("versionCode")!=version_code(payload.get("version"))):
        raise ValueError("Metadati APK non validi.")
    return payload

def show_android_download(studio):
    window=tk.Toplevel(studio)
    window.title("Scarica app Android")
    window.transient(studio)
    window.resizable(False,False)
    frame=ttk.Frame(window,padding=18);frame.pack(fill="both",expand=True)
    ttk.Label(frame,text="Scarica app Android",style="Head.TLabel").pack(anchor="w")
    ttk.Label(frame,text="Indirizzo LAN o HTTPS Tailscale del server:").pack(anchor="w",pady=(12,3))
    address=tk.StringVar(value=configured_phone_origin(studio.db.path.parent))
    entry=ttk.Entry(frame,textvariable=address,width=53);entry.pack(fill="x")
    status=ttk.Label(frame,text="Verifica l’indirizzo per mostrare il QR.",wraplength=390)
    status.pack(pady=(10,4))
    picture=ttk.Label(frame);picture.pack(pady=5)
    link=tk.StringVar();link_field=ttk.Entry(frame,textvariable=link,state="readonly",width=53)
    link_field.pack(fill="x",pady=(4,8))
    actions=ttk.Frame(frame);actions.pack(fill="x")
    def copy_link():
        if link.get():window.clipboard_clear();window.clipboard_append(link.get())
    copy=ttk.Button(actions,text="Copia link",command=copy_link,state="disabled");copy.pack(side="right")
    def clear():
        picture.configure(image="");picture.image=None;link.set("");copy.configure(state="disabled")
    def check():
        clear()
        try:origin=phone_origin(address.get())
        except ValueError as exc:status.configure(text=str(exc));return
        verify.configure(state="disabled");entry.configure(state="disabled")
        status.configure(text="Verifica APK pubblicato…")
        def done(release):
            if not window.winfo_exists():return
            verify.configure(state="normal");entry.configure(state="normal")
            if not release:status.configure(text="Nessun APK pubblicato sul server. Attendi la build del daemon.");return
            photo=tk.PhotoImage(master=window,data=base64.b64encode(qr_png(origin).read()).decode("ascii"))
            picture.configure(image=photo);picture.image=photo
            link.set(origin+INSTALL_PATH);copy.configure(state="normal")
            status.configure(text=f"Versione {release['version']} · Inquadra il QR con il telefono collegato alla rete del server.")
        def fail(_):
            if not window.winfo_exists():return
            verify.configure(state="normal");entry.configure(state="normal")
            status.configure(text="Server non raggiungibile o metadati APK non validi. Controlla l’indirizzo.")
        studio.run_job("Verifica APK Android…",lambda:available_release(origin),done,fail)
    verify=ttk.Button(actions,text="Verifica e mostra QR",command=check);verify.pack(side="left")
    address.trace_add("write",lambda *_:clear())
    if address.get():window.after(100,check)
    else:entry.focus_set()
