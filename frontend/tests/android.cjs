const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os'),vm=require('node:vm'),ts=require('typescript');
const mobile=path.resolve(__dirname,'../../mobile/android');
const pkg=require(path.join(mobile,'package.json')),lock=require(path.join(mobile,'package-lock.json')),config=require(path.join(mobile,'capacitor.config.json'));
const declared=fs.readFileSync(path.resolve(__dirname,'../src/app/core/config/version.ts'),'utf8').match(/ANDROID_VERSION\s*=\s*"([^"]+)"/)[1];
assert.equal(pkg.version,declared);
assert.equal(lock.version,pkg.version);
assert.equal(lock.packages[''].version,pkg.version);
assert.equal(pkg.dependencies['@capacitor/core'],require('../package.json').dependencies['@capacitor/core']);
assert.equal(pkg.dependencies['@capacitor/core'],pkg.dependencies['@capacitor/android']);
assert.equal(config.webDir,'www');
assert.equal(config.server.url,undefined);
assert.equal(config.server.allowNavigation,undefined);
assert.equal(config.server.cleartext,false);
const code=ts.transpileModule(fs.readFileSync(path.resolve(__dirname,'../src/app/core/services/native-studio.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
const output={};
vm.runInNewContext(code,{exports:output,URL,require:()=>({Capacitor:{isNativePlatform:()=>false,getPlatform:()=>'web'},registerPlugin:()=>({})})});
assert.equal(output.isAndroidApp(),false);
assert.equal(output.serverOrigin(' https://example.ts.net/ '),'https://example.ts.net');
for(const invalid of ['http://example.ts.net','https://user:pass@example.ts.net','https://example.ts.net/path','https://example.ts.net/?x=y','https://example.ts.net/#x','file:///etc/passwd','https://localhost'])assert.throws(()=>output.serverOrigin(invalid));
const manifest=fs.readFileSync(path.join(mobile,'native/AndroidManifest.xml'),'utf8');
assert.match(manifest,/android:usesCleartextTraffic="false"/);
assert.match(manifest,/android:name="\.ServerActivity" android:exported="false"/);
assert.doesNotMatch(fs.readFileSync(path.join(mobile,'native/ServerActivity.java'),'utf8'),/addJavascriptInterface\s*\(/);
const {validateRelease,installBrandResources}=require(path.join(mobile,'prepare.cjs'));
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'mtg-android-check-'));
try{
  const resources=path.join(tmp,'res');
  installBrandResources(resources);
  installBrandResources(resources); // re-preparing does not duplicate or corrupt resources
  for(const density of ['mdpi','hdpi','xhdpi','xxhdpi','xxxhdpi'])
    assert.ok(fs.existsSync(path.join(resources,'mipmap-'+density,'studio_launcher.png')));
  assert.match(fs.readFileSync(path.join(resources,'mipmap-anydpi-v26/studio_launcher.xml'),'utf8'),/@drawable\/studio_launcher_foreground/);
  assert.match(fs.readFileSync(path.join(resources,'values/styles.xml'),'utf8'),/@mipmap\/studio_launcher/);
  assert.match(manifest,/android:icon="@mipmap\/studio_launcher"/);
  const sha='a'.repeat(40),release=path.join(tmp,sha),app=path.join(release,'app'),assets=path.join(app,'web_dist');
  fs.mkdirSync(assets,{recursive:true});fs.mkdirSync(path.join(app,'frontend'));
  fs.mkdirSync(path.join(app,'mobile/android'),{recursive:true});
  fs.writeFileSync(path.join(app,'mobile/android/package.json'),JSON.stringify({version:pkg.version}));
  assert.throws(()=>validateRelease(release));
  fs.writeFileSync(path.join(release,'verified.json'),JSON.stringify({commit:sha,version:require('../package.json').version}));
  fs.writeFileSync(path.join(app,'frontend/package.json'),JSON.stringify({version:require('../package.json').version}));
  fs.writeFileSync(path.join(assets,'index.html'),'<app-root></app-root>');
  assert.throws(()=>validateRelease(release));
  fs.writeFileSync(path.join(assets,'main-TEST.js'),'// fixture only');
  assert.equal(validateRelease(release),assets);
  fs.writeFileSync(path.join(release,'verified.json'),JSON.stringify({commit:sha,version:'0.0.0'}));
  assert.throws(()=>validateRelease(release));
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Android: pinned SDK, secure origin, isolated native bridge, verified release validation passed.');

const updatesCode=ts.transpileModule(fs.readFileSync(path.resolve(__dirname,'../src/app/core/services/android-updates.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
const updates={};vm.runInNewContext(updatesCode,{exports:updates});
const release={available:true,appId:'it.mtgdeckstudio.app',sha256:'b'.repeat(64)};
assert.equal(updates.apkPath(release),'/api/android/download/'+'b'.repeat(64));
assert.equal(updates.apkPath({...release,sha256:'../signing/password.txt'}),'');
assert.equal(updates.apkPath({...release,appId:'other'}),'');
assert.equal(updates.apkPath({available:false}),'');
