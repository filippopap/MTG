"""Portable, shared Rule 0 report: generated from current entries, not external links."""
from io import BytesIO
from datetime import datetime
import math
from PIL import Image,ImageDraw,ImageFont
from core.version import VERSION
from services.deck_power import land_back
from services.power_scores import PROVIDERS,fingerprint

BG="#131e2b";PANEL="#1e3040";LINE="#34495a";INK="#f3f6f8";MUTED="#b1c1ce";ACCENT="#76dac1"
COLORS={"W":"#f5e9c8","U":"#83c2e9","B":"#ada2c0","R":"#ed9285","G":"#8ec8a2","C":"#bdc9d4"}
def font(n,bold=False):
    for name in (("segoeuib.ttf","DejaVuSans-Bold.ttf","Arial Bold.ttf") if bold else ("segoeui.ttf","DejaVuSans.ttf","arial.ttf")):
        try:return ImageFont.truetype(name,n)
        except OSError:pass
    return ImageFont.load_default(size=n)
def render_rule0(name,entries,a,scores):
    chosen=[(c,z,q) for c,z,q in entries if z in ("Mazzo","Comandante")]
    cmd=[c for c,z,q in chosen if z=="Comandante"]
    colors="".join(k for k in "WUBRG" if any(k in (c.get("colors") or "") for c in cmd)) or "C"
    count=sum(q for c,z,q in chosen)
    lands=sum(q for c,z,q in chosen if "Land" in c.get("type","").split(" // ")[0].split(" — ")[0])
    mdfc=sum(q for c,z,q in chosen if land_back(c))
    nonland=[(c,q) for c,z,q in chosen if "Land" not in c.get("type","").split(" // ")[0].split(" — ")[0]]
    avg=sum(float(c.get("cmc") or 0)*q for c,q in nonland)/max(1,sum(q for c,q in nonland))
    W=1200;im=Image.new("RGB",(W,3000),BG);d=ImageDraw.Draw(im)
    fsmall=font(25);fbody=font(31);fbold=font(34,True);fheading=font(42,True);fhero=font(54,True);fscore=font(53,True)
    def write(x,y,t,f,fill=INK,width=1080):
        text=str(t);lines=[]
        for para in text.splitlines() or [""]:
            line=""
            for word in para.split():
                test=(line+" "+word).strip()
                if d.textlength(test,font=f)>width and line:lines.append(line);line=word
                else:line=test
                while d.textlength(line,font=f)>width and len(line)>1:
                    n=len(line)-1
                    while n>1 and d.textlength(line[:n],font=f)>width:n-=1
                    lines.append(line[:n]);line=line[n:]
            lines.append(line)
        for line in lines:
            d.text((x,y),line,font=f,fill=fill);y+=int(f.size*1.35)
        return y
    def panel(x,y,w,h):
        d.rounded_rectangle((x,y,x+w,y+h),radius=18,fill=PANEL,outline=LINE,width=2)
    def segment(title,y):
        d.text((50,y),title,font=fbold,fill=ACCENT);return y+54
    d.rectangle((0,0,W,12),fill=ACCENT)
    y=write(50,42,"RULE 0  /  COMMANDER",fbold,ACCENT);y=write(50,y+9,name,fhero,width=1100)
    y=write(50,y+4," · ".join(c["name"] for c in cmd) or "Comandante non selezionato",fbody,MUTED)
    for i,k in enumerate(colors):
        x=52+i*56;d.ellipse((x,y+8,x+46,y+54),fill=COLORS[k]);d.text((x+23,y+31),k,font=fbold,anchor="mm",fill=BG)
    y+=80
    panel(50,y,540,145);panel(610,y,540,145)
    b=a.get("brackets")
    if b:
        d.text((75,y+16),"Bracket Commander",font=fsmall,fill=MUTED)
        for i,k in enumerate(("estimated","suggested","declared")):
            label={"estimated":"Stimato","suggested":"Suggerito","declared":"Dichiarato"}[k]
            value=str(b[k]) if b[k] is not None else "—"
            if b.get(k+"_stale"):value+="*"
            x=75+i*170
            d.text((x,y+53),label,font=fsmall,fill=MUTED)
            d.text((x,y+80),value,font=fheading,fill=ACCENT)
    else:
        d.text((75,y+20),"Bracket indicativo",font=fsmall,fill=MUTED);d.text((75,y+53),str(a["bracket"])+" · "+a["bracket_name"],font=fheading,fill=ACCENT)
    d.text((635,y+20),("Power locale (provvisorio)" if a.get("power_provisional") and a["power"] is not None else "Power locale (stima)"),font=fsmall,fill=MUTED);d.text((635,y+53),("—" if a["power"] is None else f'{a["power"]:g}/10'),font=fscore,fill=ACCENT);y+=169
    if b and (b.get("declared_stale") or b.get("suggested_stale")):y=write(50,y,"* Lista da riconfermare / suggerimento in cache non recente",fsmall,MUTED)
    y=segment("PUNTEGGI DELLA LISTA",y)
    values=[("Consistenza iniziale",scores.get("consistency",{}).get("value"),10),("Sinergia locale",a.get("synergy"),10),("Saltness locale (stima)",a.get("saltness"),10)]
    for k,label in PROVIDERS.items():
        r=scores.get("external",{}).get(k)
        if r:values.append((label,r["value"],r.get("scale",10)))
    for label,value,scale in values:
        d.text((55,y),label,font=fbody,fill=MUTED);d.text((1145,y),f"{value:g}/{scale:g}" if value is not None else "—",font=fbold,fill=INK,anchor="ra");y+=49
    y+=14
    y=write(50,y,("Lista completa · " if a["complete"] else "Lista incompleta · ")+f"{count}/100 carte · MV {avg:.2f}",fbody)
    y+=18;y=segment("CARATTERISTICHE",y)
    combos=f'{len(a["combos"])} rilevate' if a["combo_status"]=="ok" else "Non analizzate"
    facts=[("Terre",str(lands)+(f" (+{mdfc} MDFC)" if mdfc else "")),("Game Changer",str(len(a["gc"]))),("Mana veloce",str(len(a["fast"]))),("Tutor",str(a["counts"]["tutors"])),("Ramp",str(a["counts"]["ramp"])),("Pescata",str(a["counts"]["draw"])),("Interazione",str(a["counts"]["interaction"])),("Turni extra",str(len(a["extra_turns"]))+" carte"),("Mass land denial",str(len(a["mass_land_denial"]))+" rilevate"),("Combo",combos)]
    for i,(label,value) in enumerate(facts):
        x=50+(i%2)*560;yy=y+(i//2)*76
        d.rounded_rectangle((x,yy,x+540,yy+65),radius=10,fill=PANEL)
        d.text((x+15,yy+17),label,font=fsmall,fill=MUTED);d.text((x+525,yy+17),value,font=fsmall,anchor="ra",fill=INK)
    y+=math.ceil(len(facts)/2)*76+20
    if a["warnings"]:y=write(50,y,"ATTENZIONE: "+"; ".join(a["warnings"])[:335],fsmall,"#ffca91")+13
    y=write(50,y,"La scheda è un supporto alla conversazione prepartita, non una certificazione del bracket. I dati automatici possono non rilevare tutte le interazioni.",fsmall,MUTED)
    y+=18;d.line((50,y,1150,y),fill=LINE,width=2);y+=15
    y=write(50,y,f"MTG Deck Studio · {datetime.now().strftime('%d/%m/%Y')} · v{VERSION} · Lista {fingerprint(entries)[:12]}",fsmall,MUTED)
    out=BytesIO();im.crop((0,0,W,y+38)).save(out,"PNG",optimize=True);return out.getvalue()
