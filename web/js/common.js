"use strict";
"use strict";
const $=s=>document.querySelector(s), main=$("#main"), modal=$("#modal"), body=$("#modal-body"), title=$("#modal-title");
const Z={Mazzo:"Main",Sideboard:"Sideboard",Comandante:"Commander",Companion:"Companion",Maybeboard:"Maybeboard"}, formats=["Commander","Modern","Standard","Pioneer","Pauper","Legacy","Vintage","Brawl","Casual"];
const layouts={view:["Elenco","Griglia","Griglia dettagliata"],group:["Default","Tipo","Sottotipo","Mana value","Colore"],sort:["Nome","Mana value","Prezzo","Rarità","Colore"],direction:["Crescente","Decrescente"]};
let deck=null,zone="Mazzo",selected=null,filter="",game=null,gameSelected=[],pageName="decks",detailSeq=0,toastTimer=0;
function el(tag,cls="",text=""){const e=document.createElement(tag);if(cls)e.className=cls;if(text!=="")e.textContent=text;return e}
function add(parent,...children){for(const c of children)if(c!==null&&c!==undefined)parent.append(c);return parent}
function button(text,fn,cls=""){const b=el("button",cls,text);b.type="button";b.onclick=()=>Promise.resolve().then(fn).catch(err=>toast(err.message,true));return b}
function input(type="text",value="",placeholder=""){const e=el("input");e.type=type;e.value=value;e.placeholder=placeholder;return e}
function select(values,value){const e=el("select");for(const v of values){const o=el("option","",typeof v==="string"?v:v[1]);o.value=typeof v==="string"?v:v[0];e.append(o)}e.value=value;return e}
function check(text,checked=false){const e=input("checkbox");e.checked=checked;return [add(el("label"),e,document.createTextNode(text)),e]}
function label(text,node){return add(el("label"),document.createTextNode(text),node)}
function toast(text,err=false){const t=$("#toast");t.textContent=text;t.className=err?"error":"";t.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>t.hidden=true,5500)}
async function api(path,method="GET",data){const opts={method,credentials:"same-origin",headers:{"X-MTG-Request":"1"}};if(method!=="GET"){opts.headers["Content-Type"]="application/json";opts.body=JSON.stringify(data??{})}const r=await fetch("/api"+path,opts);let res;try{res=await r.json()}catch{throw Error("Risposta del server non valida.")}if(!r.ok){if(r.status===401&&path!=="/login")login();throw Error(typeof res.detail==="string"?res.detail:"Richiesta non valida.")}return res}
function openModal(name){modal.classList.remove("import-modal");title.textContent=name;body.replaceChildren();if(!modal.open)modal.showModal();return body}
$("#close-modal").onclick=()=>modal.close();
function busy(parent,msg="Caricamento…"){const e=el("p","muted",msg);parent.append(e);return e}
function price(c){const n=c?.price_eur;return n===null||n===undefined||n===""?"—":Number(n).toLocaleString("it-IT",{style:"currency",currency:"EUR"})}
function money(c){return el("span","money",price(c))}
function mana(c){const s=el("span","mana");for(const m of (c.mana||"").matchAll(/\{([^}]+)\}/g)){const x=m[1];s.append(el("span","pip "+(/^[WUBRGC]$/.test(x)?x:""),x))}return s}
function image(c,face=0,localOverride=null,onFailure=null){const img=el("img");img.alt=c.name;img.loading="lazy";img.decoding="async";const url=c.images?.[face];const local=localOverride||(c.id?"/api/cards/"+encodeURIComponent(c.id)+"/image?face="+face:null);let fallback=false;if(!url&&!local)return el("div","placeholder",c.name);img.src=(localOverride&&c.is_token?local:url)||local;img.onerror=()=>{if(url&&local&&!fallback){fallback=true;img.src=img.src.includes("/api/practice/")?url:local}else {img.replaceWith(el("div","placeholder",c.name));onFailure?.()}};return img}
function heading(name,sub=""){const h=el("div","heading");const c=el("div");add(c,el("h1","",name),sub?el("p","muted",sub):null);h.append(c);return h}
function metric(name,val){return add(el("div","metric"),el("small","",name),el("strong","",String(val)))}
function setPage(name){pageName=name;main.replaceChildren();for(const b of document.querySelectorAll("nav [data-page]"))b.classList.toggle("active",b.dataset.page===name)}
function login(){if(modal.open)modal.close();$("#nav").hidden=true;setPage("login");const form=el("form","panel login stack"),p=input("password","","Password di accesso Web");p.autocomplete="current-password";p.required=true;const msg=el("p","error");add(form,el("h1","","Accedi a Deck Studio"),el("p","muted","Usa la password impostata sul computer che ospita il server."),label("Password",p),add(el("button","primary","Accedi")),msg);form.onsubmit=async e=>{e.preventDefault();msg.textContent="Accesso in corso…";try{await api("/login","POST",{password:p.value});$("#nav").hidden=false;await showDecks()}catch(err){msg.textContent=err.message}};main.append(form)}
$("#logout").onclick=async()=>{try{await api("/logout","POST")}finally{login()}};
for(const b of document.querySelectorAll("[data-page]"))b.onclick=()=>({decks:showDecks,collection:showCollection,typical:showTypical}[b.dataset.page])().catch(e=>toast(e.message,true));
