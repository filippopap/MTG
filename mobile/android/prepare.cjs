/** Produce an Android Studio project from a daemon-verified release, without rebuilding Angular. */
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const root = __dirname;
const pkg = require('./package.json');
const config = require('./capacitor.config.json');
const android = path.join(root,'android');
const www = path.join(root,'www');
const runCap = (...args) => {
  const cap=path.join(path.dirname(require.resolve('@capacitor/cli/package.json')),'bin','capacitor');
  return execFileSync(process.execPath,[cap,...args],{cwd:root,stdio:'inherit'});
};

function validateRelease(directory) {
  const dir=path.resolve(directory);
  const marker=JSON.parse(fs.readFileSync(path.join(dir,'verified.json'),'utf8'));
  if (!/^[a-f0-9]{40,64}$/.test(marker.commit) || marker.commit!==path.basename(dir) || !/^\d{1,3}\.\d{1,3}\.\d{1,3}$/.test(marker.version??""))
    throw Error('Seleziona una release web verificata dal daemon (cartella SHA, non il checkout).');
  const app=path.join(dir,'app');
  const manifest=JSON.parse(fs.readFileSync(path.join(app,'frontend','package.json'),'utf8'));
  const nativeManifest=JSON.parse(fs.readFileSync(path.join(app,'mobile/android/package.json'),'utf8'));
  if(nativeManifest.version!==pkg.version)throw Error('Versione Android del checkout diversa dalla release verificata.');
  const assets=path.join(app,'web_dist');
  const html=fs.readFileSync(path.join(assets,'index.html'),'utf8');
  if (manifest.version!==marker.version || !html.includes('<app-root>') || !fs.readdirSync(assets).some(name=>/^main[-.].+\.js$/.test(name)))
    throw Error('Artefatti Angular mancanti o versione non corrispondente.');
  return assets;
}
function replaceOnce(file,pattern,value) {
  const before=fs.readFileSync(file,'utf8');
  if (!pattern.test(before)) throw Error('Template Capacitor inatteso: '+file);
  fs.writeFileSync(file,before.replace(pattern,value));
}
function installBrandResources(res) {
  fs.cpSync(path.join(root,'native','res'),res,{recursive:true,force:true});
  // Remove the former custom icon in existing generated projects; the manifest
  // now selects the legacy density icon or API 26+ adaptive launcher.
  fs.rmSync(path.join(res,'drawable-nodpi','studio_icon.png'),{force:true});
}
function installNative() {
  const main=path.join(android,'app','src','main');
  const java=path.join(main,'java',...config.appId.split('.'));
  fs.mkdirSync(java,{recursive:true});
  for (const name of ['MainActivity.java','NativeStudioPlugin.java','ServerActivity.java'])
    fs.copyFileSync(path.join(root,'native',name),path.join(java,name));
  const manifest=path.join(main,'AndroidManifest.xml');
  // Replace the pinned template manifest deterministically; do not touch the daemon copy.
  fs.copyFileSync(path.join(root,'native','AndroidManifest.xml'),manifest);
  installBrandResources(path.join(main,'res'));
  const gradle=path.join(android,'app','build.gradle');
  const [major,minor,patch]=pkg.version.split('.').map(Number);
  replaceOnce(gradle,/versionCode\s+\d+/, 'versionCode '+(major*1000000+minor*1000+patch));
  replaceOnce(gradle,/versionName\s+"[^"]+"/, 'versionName "'+pkg.version+'"');
}
function main() {
  if(process.argv[2]==='--open'){
    if(!fs.existsSync(path.join(android,'app','build.gradle')))throw Error('Esegui prima npm run prepare:android.');
    runCap('open','android');return;
  }
  if(process.argv.length!==3)throw Error('Uso: npm run prepare:android -- "PERCORSO_RELEASE_SHA"');
  const assets=validateRelease(process.argv[2]);
  const stage=fs.mkdtempSync(path.join(root,'.www-'));
  try {
    fs.cpSync(assets,stage,{recursive:true});
    // Native startup is packaged, not reliant on a service worker or PWA installation.
    fs.rmSync(path.join(stage,'studio-worker.js'),{force:true});
    fs.rmSync(www,{recursive:true,force:true});fs.renameSync(stage,www);
  } finally {fs.rmSync(stage,{recursive:true,force:true});}
  if(!fs.existsSync(android))runCap('add','android');
  installNative();runCap('sync','android');
  console.log('Progetto Android pronto. Nessuna build Angular o Gradle eseguita.');
}
if(require.main===module){
  try{main();}catch(err){console.error(err.message);process.exitCode=1;}
}
module.exports={validateRelease,installBrandResources};
