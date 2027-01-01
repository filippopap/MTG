const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.join(__dirname, '..');
const manifest = require('node:fs').readFileSync(path.join(root, 'public/manifest.webmanifest'), 'utf8');
const m = JSON.parse(manifest);
assert.equal(m.id, '/');
assert.equal(m.start_url, '/');
assert.equal(m.scope, '/');
assert.equal(m.display, 'standalone');
assert.equal(m.prefer_related_applications, false);
for (const size of [192, 512]) {
  const icons = ['any', 'maskable'].map(purpose => m.icons.find(i => i.sizes === size+'x'+size && i.purpose === purpose));
  assert.ok(icons.every(Boolean));
  assert.notEqual(icons[0].src, icons[1].src);
  for (const icon of icons) {
    const png = fs.readFileSync(path.join(root, 'public', icon.src));
    assert.equal(png.readUInt32BE(16), size);
    assert.equal(png.readUInt32BE(20), size);
  }
}
const angular = require('../angular.json');
assert.ok(angular.projects.studio.architect.build.options.assets.some(a => a.input === 'public' && a.output === '/'));
assert.ok(fs.readFileSync(path.join(root, 'src/index.html'), 'utf8').includes('rel="manifest" href="/manifest.webmanifest"'));

async function workerTest() {
  const listeners = {}, calls = [], storage = new Map(), clients = new Map();
  const origin='https://studio.test';
  const caches={
    open:async name=>{
      if(!storage.has(name)) storage.set(name,new Map());
      const map=storage.get(name);
      return {match:async key=>map.get(key)?.clone(),put:async(key,r)=>map.set(key,r.clone())};
    },keys:async()=>[...storage.keys()],delete:async key=>storage.delete(key)
  };
  let version='4.55.0', identity='a'.repeat(64), offline=false, broken=false;
  const assets=['/main-ABCDEFG1.js','/styles-ABCDEFG2.css'];
  vm.runInNewContext(fs.readFileSync(path.join(root,'public/studio-worker.js'),'utf8'),{
    self:{location:{origin},addEventListener:(name,fn)=>listeners[name]=fn,skipWaiting:async()=>{},clients:{claim:async()=>{},get:async id=>clients.get(id)}},
    URL,Response,caches,
    fetch:async(req,opts)=>{
      calls.push({req,opts});if(offline)throw Error('offline');
      const path=new URL(typeof req==='string'?req:req.url).pathname;
      if(path==='/life-offline-assets.json')return new Response(JSON.stringify({version,identity,shell:identity,assets}));
      if(path==='/offline-life')return new Response('local shell '+version,{headers:{'X-MTG-Offline-Shell':identity}});
      if(assets.includes(path))return new Response('static '+version,{status:broken?404:200,headers:{'Content-Type':path.endsWith('.js')?'application/javascript':'text/css'}});
      return new Response('online '+version,{status:version==='unavailable'?503:200});
    }
  });
  const request=(p,method='GET',mode='navigate',clientId='')=>{
    let result;listeners.fetch({request:{url:origin+p,method,mode},clientId,respondWith:p=>result=p});return result;
  };
  async function prepare(){
    let result,pending;listeners.message({data:{type:'PREPARE_LIFE_OFFLINE'},ports:[{postMessage:v=>result=v}],waitUntil:p=>pending=p});await pending;return result;
  }
  for(const [p,method,mode] of [['/api/health','GET','navigate'],['/api/session','GET','cors'],['/api/decks','POST','cors'],['/healthz','GET','navigate'],['/icons/icon-192.png','GET','no-cors']])
    assert.equal(request(p,method,mode),undefined);
  assert.equal(calls.length,0);
  assert.equal(await (await request('/dashboard')).text(),'online 4.55.0');
  assert.equal(calls[0].opts.cache,'no-store');
  assert.equal((await prepare()).ready,true);
  assert.equal((await prepare()).version,'4.55.0');
  assert.ok([...storage.values()].flatMap(m=>[...m.keys()]).every(url=>!url.includes('/api/')));
  // New release interrupted: preserve previous complete offline snapshot.
  version='4.56.0';identity='b'.repeat(64);broken=true;
  const failed=await prepare();assert.equal(failed.ready,true);assert.equal(failed.version,'4.55.0');assert.equal(failed.error,true);
  broken=false;version='4.54.0'; // rollback online must never return the 4.55 shell.
  assert.equal(await (await request('/dashboard')).text(),'online 4.54.0');
  assert.equal(await (await request('/main-ABCDEFG1.js','GET','cors','online')).text(),'static 4.54.0');
  offline=true;
  const redirect=await request('/');assert.equal(redirect.headers.get('Location'),origin+'/offline-life');
  assert.equal(await (await request('/offline-life')).text(),'local shell 4.55.0');
  clients.set('local',{url:origin+'/offline-life'});
  assert.equal(await (await request('/main-ABCDEFG1.js','GET','cors','local')).text(),'static 4.55.0');
  await assert.rejects(request('/main-ABCDEFG1.js','GET','cors','online'));
  assert.equal((await request('/decks/mine')).status,503);
  console.log('PWA: prepared offline shell, interrupted update, offline launch, API bypass and online rollback passed.');
}
workerTest().catch(error=>{console.error(error);process.exitCode=1;});
