const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),ts=require('typescript');
const file=require('node:path').resolve(__dirname,'../src/app/core/services/life-device.service.ts');
const code=ts.transpileModule(fs.readFileSync(file,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,experimentalDecorators:true}}).outputText;
function signal(v){const f=()=>v;f.set=n=>v=n;return f;}
const store=new Map(),localStorage={getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v)};
const document=new EventTarget();
document.visibilityState='visible';document.fullscreenEnabled=true;
document.documentElement={requestFullscreen:async()=>{document.fullscreenElement=document.documentElement;document.dispatchEvent(new Event('fullscreenchange'));}};
document.exitFullscreen=async()=>{document.fullscreenElement=null;document.dispatchEvent(new Event('fullscreenchange'));};
const locks=[],vibrations=[];
function makeLock(){const lock=new EventTarget();lock.released=false;lock.release=async()=>{lock.released=true;lock.dispatchEvent(new Event('release'));};locks.push(lock);return lock;}
const navigator={wakeLock:{request:async()=>makeLock()},vibrate:ms=>vibrations.push(ms)};
const window={isSecureContext:true},exportsObject={};
vm.runInNewContext(code,{exports:exportsObject,require:()=>({Injectable:()=>x=>x,signal}),window,document,navigator,localStorage});
const {LifeDeviceService}=exportsObject;
const settle=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
  let device=new LifeDeviceService();await settle();
  assert.equal(device.wakeState(),'active');
  document.visibilityState='hidden';document.dispatchEvent(new Event('visibilitychange'));await settle();
  assert.equal(locks[0].released,true);assert.equal(device.wakeState(),'waiting');
  document.visibilityState='visible';document.dispatchEvent(new Event('visibilitychange'));await settle();
  assert.equal(device.wakeState(),'active');assert.equal(locks.length,2);
  device.feedback(10);device.setHaptic(false);device.feedback(20);assert.deepEqual(vibrations,[10]);
  await device.toggleFullscreen();assert.equal(device.fullscreen(),true);
  device.setWake(false);await settle();assert.equal(device.wakeState(),'off');assert.equal(locks[1].released,true);
  device.ngOnDestroy();await settle();assert.equal(document.fullscreenElement,null);
  device=new LifeDeviceService();await settle();assert.equal(device.wakeEnabled(),false);assert.equal(device.hapticEnabled(),false);
  let resolveLock; navigator.wakeLock.request=()=>new Promise(resolve=>{resolveLock=resolve;});
  device.setWake(true);device.ngOnDestroy();const late=makeLock();resolveLock(late);await settle();assert.equal(late.released,true);
  window.isSecureContext=false;delete navigator.vibrate;
  device=new LifeDeviceService();await settle();assert.equal(device.wakeState(),'unavailable');assert.equal(device.hapticSupported,false);device.ngOnDestroy();
  console.log('Life Counter device: wake lock lifecycle, preferences, haptics, fullscreen and fallback passed.');
})().catch(error=>{console.error(error);process.exitCode=1;});
