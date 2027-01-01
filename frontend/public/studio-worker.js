/* Only a public, local-only Life Counter shell is cached. Normal Studio
   navigations remain network-first; no API payload or session is cached. */
const META = 'mtg-life-meta-v1';
const PREFIX = 'mtg-life-static-v1-';
const root = self.location.origin;
const absolute = path => new URL(path, root).href;
const marker = absolute('/__mtg-life-ready');
const shellUrl = absolute('/offline-life');
const assetPattern = /^\/[A-Za-z0-9_-]+-[A-Za-z0-9]{8,64}\.(?:js|css)$/;
let preparing;
self.addEventListener('install', event => event.waitUntil(self.skipWaiting()));
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));

async function ready() {
  const meta = await caches.open(META);
  const markerResponse = await meta.match(marker);
  if (!markerResponse) return null;
  const info = await markerResponse.json();
  if (!/^mtg-life-static-v1-[a-f0-9]{64}$/.test(info.cache) ||
      !Array.isArray(info.assets) || !info.assets.every(path => assetPattern.test(path))) return null;
  const cache = await caches.open(info.cache);
  if (!await cache.match(shellUrl)) return null;
  return {info,cache};
}
async function prepare() {
  const response = await fetch(absolute('/life-offline-assets.json'), {cache:'no-store', credentials:'omit'});
  if (!response.ok) throw Error('Manifest offline non disponibile');
  const manifest = await response.json();
  if (!/^[a-f0-9]{64}$/.test(manifest.identity) || !/^[a-f0-9]{64}$/.test(manifest.shell) ||
      typeof manifest.version !== 'string' || !Array.isArray(manifest.assets) || manifest.assets.length > 150 ||
      !manifest.assets.length || !manifest.assets.every(p => typeof p === 'string' && assetPattern.test(p))) throw Error('Manifest offline non valido');
  const name = PREFIX+manifest.identity;
  const previous = await ready();
  if (previous?.info.cache === name && (await Promise.all(manifest.assets.map(p=>previous.cache.match(absolute(p))))).every(Boolean)) return manifest.version;
  const staging = await caches.open(name);
  try {
    const shell = await fetch(shellUrl,{cache:'no-store',credentials:'omit'});
    if (!shell.ok || shell.headers.get('X-MTG-Offline-Shell') !== manifest.shell) throw Error('Release cambiata durante la preparazione');
    await staging.put(shellUrl,shell);
    for(let i=0;i<manifest.assets.length;i+=6) {
      await Promise.all(manifest.assets.slice(i,i+6).map(async path=>{
        const url=absolute(path),r=await fetch(url,{cache:'no-store',credentials:'omit'});
        const mime=r.headers.get('content-type')||'';
        if(!r.ok||r.redirected||!(path.endsWith('.js')?/javascript|ecmascript/i.test(mime):/text\/css/i.test(mime)))throw Error('Asset offline non valido');
        await staging.put(url,r);
      }));
    }
    const meta=await caches.open(META);
    await meta.put(marker,new Response(JSON.stringify({cache:name,version:manifest.version,assets:manifest.assets})));
    // Keep an old complete snapshot until the new one has been fully fetched.
    for(const key of await caches.keys())if(key.startsWith(PREFIX)&&key!==name&&key!==previous?.info.cache)await caches.delete(key);
    return manifest.version;
  }catch(error){if(previous?.info.cache!==name)await caches.delete(name);throw error;}
}
self.addEventListener('message',event=>{
  if(event.data?.type!=='PREPARE_LIFE_OFFLINE')return;
  if(!preparing)preparing=prepare().finally(()=>{preparing=null;});
  event.waitUntil((async()=>{
    try{const version=await preparing;event.ports[0]?.postMessage({ready:true,version});}
    catch {
      const previous=await ready().catch(()=>null);
      event.ports[0]?.postMessage({ready:!!previous,version:previous?.info.version,error:true});
    }
  })());
});

function unavailable() {
  return new Response(`<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>MTG Deck Studio · Server non raggiungibile</title>
    <body style="background:#111a24;color:#eef6fa;font:16px system-ui;padding:24px;max-width:480px;margin:auto">
    <h1>Server non raggiungibile</h1><p>Controlla Tailscale e il server. Se hai preparato il Life Counter, puoi usarlo senza connessione.</p>
    <p><a style="color:#70d9bf" href="/offline-life">Life Counter offline</a> · <a style="color:#70d9bf" href="">Riprova</a></p></body></html>`,
    {status:503,headers:{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"}});
}
const localPaths = new Set(['/','/dashboard','/login','/life-counter','/offline-life']);
async function navigation(request,url) {
  // Explicit local route must use a complete snapshot when available
  // (also when the server is available or rolling back).
  if(url.pathname==='/offline-life'){
    const snapshot=await ready().catch(()=>null);
    if(snapshot)return snapshot.cache.match(shellUrl);
  }
  let network;
  try {
    network=await fetch(request,{cache:'no-store'});
    if(![502,503,504].includes(network.status))return network;
  }catch{}
  if(localPaths.has(url.pathname)){
    const snapshot=await ready().catch(()=>null);
    if(snapshot)return url.pathname==='/offline-life'?snapshot.cache.match(shellUrl):Response.redirect(shellUrl,302);
  }
  return network||unavailable();
}
async function offlineAsset(event) {
  // Only the explicit offline page may load cached bundles; online Studio
  // never falls back to cached code, even when a release was rolled back.
  const client=event.clientId?await self.clients.get(event.clientId):null;
  if(client&&new URL(client.url).pathname==='/offline-life'){
    const snapshot=await ready().catch(()=>null);
    if(snapshot){const response=await snapshot.cache.match(event.request.url);if(response)return response;}
    // An offline page already loading the preceding snapshot can finish
    // using its exact fingerprinted asset, even during a new preparation.
    for(const key of await caches.keys())if(key.startsWith(PREFIX)&&key!==snapshot?.info.cache){
      const response=await (await caches.open(key)).match(event.request.url);if(response)return response;
    }
  }
  return fetch(event.request);
}
self.addEventListener('fetch',event=>{
  const request=event.request,url=new URL(request.url);
  if(request.method!=='GET'||url.origin!==root||url.pathname.startsWith('/api/')||url.pathname==='/api'||url.pathname==='/healthz')return;
  if(request.mode==='navigate')event.respondWith(navigation(request,url));
  else if(assetPattern.test(url.pathname)&&!url.search)event.respondWith(offlineAsset(event));
});
