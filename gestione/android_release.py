"""Optional, non-blocking APK publication following successful web activation."""
from __future__ import annotations
import argparse, contextlib, hashlib, json, logging, os, re, secrets, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path
from core.android_distribution import APP_ID, latest, apk_path, public_dir, version_code, android_version
from core.runtime import data_dir
from core.android_inputs import source_fingerprint
from gestione.release_process import run_logged, configure_utf8_output

LOG=logging.getLogger("mtg-reload")
MARKER="android-build.enabled"

def read_json(path):
    try:return json.loads(path.read_text(encoding="utf-8"))
    except (OSError,ValueError):return {}

def atomic_json(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix=".pending-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(value,f);f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    finally:Path(name).unlink(missing_ok=True)

@contextlib.contextmanager
def build_lock(directory):
    directory.mkdir(parents=True,exist_ok=True)
    with (directory/"build.lock").open("a+b") as lock:
        lock.seek(0,2)
        if lock.tell()==0:lock.write(b"0");lock.flush()
        lock.seek(0)
        if os.name=="nt":
            import msvcrt
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield

def toolchain(data=None):
    env=dict(os.environ)
    env.pop("MTG_WATCH_PARENT",None)
    config=read_json(Path(data)/"android-toolchain.json") if data is not None else {}
    if not isinstance(config,dict):config={}
    default_sdk=Path(os.environ.get("LOCALAPPDATA",Path.home()))/"Android"/"Sdk"
    sdk=Path(config.get("sdk") or env.get("ANDROID_HOME") or env.get("ANDROID_SDK_ROOT") or default_sdk).resolve()
    tools=sdk/"build-tools"/"35.0.0"
    if not (sdk/"platforms"/"android-35"/"android.jar").is_file() or not tools.is_dir():
        raise RuntimeError("SDK Android 35 e Build-Tools 35.0.0 richiesti (ANDROID_HOME).")
    java=config.get("java") or env.get("JAVA_HOME")
    if not java and os.name=="nt":
        jbr=Path(env.get("ProgramFiles",r"C:\Program Files"))/"Android"/"Android Studio"/"jbr"
        if jbr.is_dir():java=str(jbr)
    if java:
        env["JAVA_HOME"]=java;env["PATH"]=str(Path(java)/"bin")+os.pathsep+env.get("PATH","")
    env["ANDROID_HOME"]=str(sdk);env["ANDROID_SDK_ROOT"]=str(sdk)
    suffix=".exe" if os.name=="nt" else ""
    signer=tools/("apksigner.bat" if os.name=="nt" else "apksigner")
    align=tools/("zipalign"+suffix);aapt=tools/("aapt"+suffix)
    npm=config.get("npm") or shutil.which("npm.cmd" if os.name=="nt" else "npm",path=env.get("PATH"))
    if npm and not Path(npm).is_file():npm=None
    if npm:env["PATH"]=str(Path(npm).parent)+os.pathsep+env.get("PATH","")
    keytool=shutil.which("keytool",path=env.get("PATH"))
    if not npm or not keytool or not all(p.is_file() for p in (signer,align,aapt)):
        raise RuntimeError("Node/npm, JDK 21, apksigner, zipalign e aapt richiesti.")
    return env,npm,keytool,signer,align,aapt

def signing_material(root, keytool, env, run):
    private=root/"signing";private.mkdir(mode=0o700,parents=True,exist_ok=True)
    key=private/"studio.p12";password=private/"password.txt"
    if key.exists()!=password.exists():
        raise RuntimeError("Materiale di firma incompleto: ripristina il backup, non rigenerare la chiave.")
    if not key.exists():
        if (root/"public"/"latest.json").exists():raise RuntimeError("Chiave originale mancante: ripristina il backup.")
        # Create with exclusive permissions, never pass password as an argument or to Gradle/npm.
        secret=secrets.token_urlsafe(36)
        fd=os.open(password,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w",encoding="ascii") as f:f.write(secret)
        signing_env=dict(env,MTG_ANDROID_SIGN_PASS=secret)
        run([keytool,"-genkeypair","-keystore",key,"-storetype","PKCS12","-alias","mtg-studio",
             "-keyalg","RSA","-keysize","3072","-validity","10000","-dname","CN=MTG Deck Studio",
             "-storepass:env","MTG_ANDROID_SIGN_PASS","-keypass:env","MTG_ANDROID_SIGN_PASS","-noprompt"],
            "Creazione chiave Android",signing_env,120)
        if os.name!="nt":key.chmod(0o600)
    return key,dict(env,MTG_ANDROID_SIGN_PASS=password.read_text(encoding="ascii").strip())

def publish(data, apk, commit, version, active_state, cert, compatible=None):
    # An equivalent active, health-checked release is also eligible. Retain the actual APK source SHA.
    current=compatible or (lambda:read_json(active_state).get("commit")==commit)
    if not current():return False
    if not (data/MARKER).exists():return False
    previous=latest(data);code=version_code(version)
    if previous and code<=previous["versionCode"]:return False
    with apk.open("rb") as stream:digest=hashlib.file_digest(stream,"sha256").hexdigest()
    if not re.fullmatch(r"[a-f0-9]{64}",cert):raise RuntimeError("Certificato APK non valido.")
    if previous and previous["certSha256"]!=cert:raise RuntimeError("Certificato cambiato: ripristina la chiave originale.")
    dest=apk_path(data,digest);dest.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=dest.parent,prefix=".apk-")
    os.close(fd)
    try:
        shutil.copyfile(apk,tmp);os.replace(tmp,dest)
        if not current() or not (data/MARKER).exists():return False
        atomic_json(dest.parent/"latest.json",{"appId":APP_ID,"version":version,"versionCode":code,
                    "commit":commit,"sha256":digest,"size":dest.stat().st_size,"certSha256":cert})
    finally:Path(tmp).unlink(missing_ok=True)
    # Keep current and previous immutable binaries, so an in-flight download can finish.
    keep={digest,previous["sha256"] if previous else ""}
    for p in dest.parent.glob("*.apk"):
        if p.stem not in keep:
            try:p.unlink()
            except OSError:pass
    return True

class BuildCancelled(Exception):
    """The selected release is no longer active or APK generation was disabled."""


def assert_current(data, active_state, commit, compatible=None):
    if not (data/MARKER).is_file() or not (compatible() if compatible else read_json(active_state).get("commit")==commit):
        raise BuildCancelled("Build APK superata o disabilitata.")


class CompatibleRelease:
    """Compare only verified releases from the same immutable release cache."""
    def __init__(self, release, state_path):
        self.release=Path(release)
        self.state_path=Path(state_path)
        self.identity=self.target(self.release)
        self.cache={self.release.name:self.identity}

    @staticmethod
    def target(release):
        if read_json(release/"verified.json").get("commit")!=release.name:
            raise ValueError("Release non verificata.")
        return android_version(release/"app"),source_fingerprint(release/"app")

    def __call__(self):
        commit=read_json(self.state_path).get("commit")
        if not isinstance(commit,str) or not re.fullmatch(r"[a-f0-9]{40,64}",commit):return False
        if commit not in self.cache:
            try:self.cache[commit]=self.target(self.release.parent/commit)
            except (OSError,ValueError,TypeError,KeyError):return False
        return self.cache[commit]==self.identity


def gradle_args(gradle, mobile):
    # Gradle User Home remains persistent; only Gradle-keyed task outputs are reused.
    # Limit parallel workers to avoid starving the active web server.
    return [gradle,"-p",mobile/"android","--daemon","--build-cache","--parallel","--no-watch-fs",
            "--max-workers=2","-Dorg.gradle.jvmargs=-Xmx2048m -Dfile.encoding=UTF-8","assembleRelease"]


def build(data,release,active_state):
    root=data/"android-release"
    with build_lock(root):
        marker=read_json(release/"verified.json");commit=marker.get("commit");version=android_version(release/"app")
        if not isinstance(commit,str) or not re.fullmatch(r"[a-f0-9]{40,64}",commit) or commit!=release.name:
            raise RuntimeError("Release non attiva o non verificata.")
        if (old:=latest(data)) and old["versionCode"]>=version_code(version):return
        compatible=CompatibleRelease(release,active_state)
        assert_current(data,active_state,commit,compatible)
        env,npm,keytool,signer,align,aapt=toolchain(data)
        with tempfile.TemporaryDirectory(prefix="build-",dir=root) as work:
            copied=Path(work)/commit;app=copied/"app";mobile=app/"mobile"/"android"
            shutil.copytree(release/"app"/"mobile"/"android",mobile,ignore=shutil.ignore_patterns("node_modules","android","www",".www-*"))
            shutil.copytree(release/"app"/"web_dist",app/"web_dist")
            (app/"frontend").mkdir();shutil.copyfile(release/"app"/"frontend"/"package.json",app/"frontend"/"package.json")
            shutil.copyfile(release/"verified.json",copied/"verified.json")
            started=time.time()
            status=root/"status.json"
            def progress(state,phase="",finished=False):
                atomic_json(status,{"state":state,"commit":commit,"version":version,"phase":phase,
                                    "started":started,"updated":time.time(),"finished":time.time() if finished else None})
            def cancel():assert_current(data,active_state,commit,compatible)
            def run(args,label,command_env=env,timeout=900):
                if label!="Creazione chiave Android":cancel()
                progress("building",label)
                # Key creation must finish atomically; do not interrupt it on a new web release.
                def emit(line):
                    print(line,flush=True)
                    if line.startswith("IN CORSO "):progress("building",label)
                run_logged(args,label=label,cwd=mobile,env=command_env,timeout=timeout,
                           emit=emit,
                           cancel=None if label=="Creazione chiave Android" else cancel)
                cancel()
            try:
                run([npm,"ci","--prefer-offline"],"Dipendenze Android")
                run([npm,"run","prepare:android","--",copied],"Capacitor sync")
                gradle=mobile/"android"/("gradlew.bat" if os.name=="nt" else "gradlew")
                if os.name!="nt":gradle.chmod(0o755)
                run(gradle_args(gradle,mobile),"Gradle APK release",timeout=3600)
                unsigned=mobile/"android"/"app"/"build"/"outputs"/"apk"/"release"/"app-release-unsigned.apk"
                if not unsigned.is_file():raise RuntimeError("Gradle non ha prodotto APK unsigned.")
                aligned=Path(work)/"aligned.apk";signed=Path(work)/"signed.apk"
                run([align,"-P","16","-f","4",unsigned,aligned],"Zipalign APK")
                cancel()
                key,sign_env=signing_material(root,keytool,env,run)
                run([signer,"sign","--ks",key,"--ks-key-alias","mtg-studio","--ks-pass","env:MTG_ANDROID_SIGN_PASS",
                     "--key-pass","env:MTG_ANDROID_SIGN_PASS","--out",signed,aligned],"Firma APK",sign_env,120)
                run([signer,"verify","--verbose","--print-certs",signed],"Verifica firma APK",timeout=120)
                cert_info=subprocess.check_output([str(signer),"verify","--print-certs",str(signed)],env=env,text=True,encoding="utf-8",errors="replace",timeout=120)
                certs=re.findall(r"certificate SHA-256 digest: ([a-fA-F0-9]{64})",cert_info)
                if len(certs)!=1:raise RuntimeError("Certificato di firma non verificabile.")
                info=subprocess.check_output([str(aapt),"dump","badging",str(signed)],env=env,text=True,encoding="utf-8",errors="replace",timeout=30)
                if not re.search(r"^package: name='"+re.escape(APP_ID)+r"' versionCode='"+str(version_code(version))+r"' versionName='"+re.escape(version)+r"'",info,re.M):
                    raise RuntimeError("Application ID o versione APK inattesi.")
                cancel()
                if not publish(data,signed,commit,version,active_state,certs[0].lower(),compatible):
                    raise BuildCancelled("APK non pubblicato: release superata o disabilitata.")
                progress("ready",finished=True)
                print("APK pubblicato.",flush=True)
            except BuildCancelled as exc:
                progress("cancelled",finished=True)
                print(str(exc),flush=True)
            except BaseException:
                progress("failed",finished=True)
                raise


class AndroidBuildSupervisor:
    """One optional subprocess; never blocks or rejects web activation."""
    def __init__(self,data,state_path):
        self.data=data;self.state_path=state_path;self.child=None;self.commit=None;self.retry=0;self.identity=None;self.identity_commit=None;self.active_identity=None
    def tick(self,active):
        if self.child is not None:
            code=self.child.poll()
            if code is None:return
            LOG.info("Build APK terminata (codice %s). Log: %s",code,self.data/"android-release"/"build.log")
            self.child=None;self.retry=time.monotonic()+300
            status=self.data/"android-release/status.json"
            job=read_json(status)
            if job.get("commit")==self.commit and job.get("state") in ("queued","building"):
                atomic_json(status,{**job,"state":"failed","finished":time.time()})
        if not active or not (self.data/MARKER).is_file():return
        marker=read_json(active/"verified.json");old=latest(self.data)
        if marker.get("commit")!=active.name or read_json(self.state_path).get("commit")!=active.name:return
        try:
            target=android_version(active/"app")
            code=version_code(target)
        except (OSError,ValueError,TypeError,KeyError):return
        if old and old["versionCode"]>=code:return
        if self.identity_commit!=active.name:
            self.active_identity=(target,source_fingerprint(active/"app"));self.identity_commit=active.name
        if self.identity==self.active_identity and time.monotonic()<self.retry:return
        try:
            from gestione.release_manager import python_path
            log=self.data/"android-release"/"build.log";log.parent.mkdir(parents=True,exist_ok=True)
            atomic_json(log.parent/"status.json",{"state":"queued","commit":active.name,
                        "version":target,"started":time.time(),"updated":time.time(),"phase":""})
            with log.open("ab") as out:
                self.child=subprocess.Popen([str(python_path(active)),"-m","gestione.android_release","--build",str(active),"--active-state",str(self.state_path),"--data-dir",str(self.data)],
                    cwd=active/"app",stdout=out,stderr=subprocess.STDOUT,
                    env=dict(os.environ,PYTHONIOENCODING="utf-8",PYTHONUNBUFFERED="1"),
                    **({"creationflags":subprocess.CREATE_NEW_PROCESS_GROUP} if os.name=="nt" else {"start_new_session":True}))
            self.commit=active.name;self.identity=self.active_identity;LOG.info("Build APK avviata in background: %s",active.name)
        except (OSError,ValueError,RuntimeError) as exc:
            self.commit=active.name;self.identity=self.active_identity;self.retry=time.monotonic()+300
            atomic_json(self.data/"android-release/status.json",{"state":"failed","commit":active.name,"version":target,"started":time.time(),"finished":time.time()})
            LOG.warning("Build APK non avviata: %s",exc)
    def retained_commit(self):
        return self.commit if self.child is not None and self.child.poll() is None else ""
    def close(self):
        if self.child is not None:
            from gestione.auto_restart import stop_child
            stop_child(self.child)

def main():
    configure_utf8_output()
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--data-dir",type=Path,default=data_dir())
    group=parser.add_mutually_exclusive_group(required=True);group.add_argument("--enable",action="store_true");group.add_argument("--disable",action="store_true");group.add_argument("--build",type=Path)
    parser.add_argument("--active-state",type=Path);args=parser.parse_args();data=args.data_dir.resolve()
    if args.enable:
        toolchain(data);data.mkdir(parents=True,exist_ok=True);(data/MARKER).touch();print("Build Android abilitata.")
    elif args.disable:(data/MARKER).unlink(missing_ok=True)
    else:
        if not args.active_state or not (data/MARKER).is_file():raise RuntimeError("Build Android non abilitata.")
        def cancel(*_):raise KeyboardInterrupt
        signal.signal(signal.SIGTERM,cancel)
        if hasattr(signal,"SIGBREAK"):signal.signal(signal.SIGBREAK,cancel)
        try:build(data,args.build.resolve(),args.active_state.resolve())
        except BuildCancelled as exc:print(str(exc),flush=True)

if __name__=="__main__":main()
