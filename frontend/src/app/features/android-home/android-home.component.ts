import { Component, HostListener, inject, OnDestroy, signal, WritableSignal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ANDROID_VERSION } from '@core/config/version';
import { LIFE_CONTEXT, LifeContext } from '@core/services/life-context';
import { NativeStudio, serverOrigin } from '@core/services/native-studio';
import { AndroidUpdate, apkPath } from '@core/services/android-updates';
import { LifeCounter } from '@features/life-counter/life-counter.component';

const SERVER_KEY = 'mtg-android-server-v1';
function savedServer() {
  try { return localStorage.getItem(SERVER_KEY) || ''; } catch { return ''; }
}

@Component({
  selector: 'studio-android-home',
  standalone: true,
  imports: [FormsModule, LifeCounter],
  templateUrl: './android-home.component.html',
  styleUrl: './android-home.component.css',
  providers: [{provide: LIFE_CONTEXT, useFactory: () => {
    const localLife = signal(false);
    return {
      localOnly:true, localLife, nativeAndroid:true, offlineReady:signal('ready'), auth:signal(false),
      expanded:signal(true), prepareOffline:async()=>{},
      api:async()=>{throw Error('Disponibile solo con il server connesso.');},
      navigate:async()=>{localLife.set(false);}
    };
  }}]
})
export class AndroidHome implements OnDestroy {
  readonly version = ANDROID_VERSION;
  readonly context = injectAndroidContext();
  server = savedServer();
  message = '';
  busy = false;
  update = signal<AndroidUpdate|null>(null);
  updateStatus = signal('');
  checking = signal(false);
  private checkedOrigin = '';
  private timer = setInterval(()=>{if(!document.hidden&&!this.context.localLife())void this.checkUpdate();},60000);
  constructor(){if(this.server)void this.checkUpdate();}
  @HostListener('document:visibilitychange') visible(){if(!document.hidden&&!this.context.localLife())void this.checkUpdate();}
  async checkUpdate(){
    if(this.checking()||!this.server.trim())return;
    this.checking.set(true);this.update.set(null);
    try{
      const url=serverOrigin(this.server);
      const result=await NativeStudio.checkUpdate({url});
      // Discard a response if the configured endpoint changed in flight.
      if(serverOrigin(this.server)!==url)return;
      this.checkedOrigin=url;this.update.set(result);
      this.updateStatus.set(!result.available?'Nessun APK pubblicato.':result.updateAvailable?'Nuova versione '+result.version+' disponibile.':'App aggiornata.');
    }catch{this.updateStatus.set('Controllo non disponibile. Verifica Tailscale e riprova.');}
    finally{this.checking.set(false);}
  }
  async downloadUpdate(){
    const result=this.update();
    if(!result?.signatureMatches||!result.updateAvailable||!apkPath(result))return;
    try{if(serverOrigin(this.server)!==this.checkedOrigin)return;await NativeStudio.openUpdate({url:this.checkedOrigin,sha256:result.sha256!});}
    catch{this.updateStatus.set('Impossibile aprire il download.');}
  }
  ngOnDestroy(){clearInterval(this.timer);}


  life() { this.context.expanded.set(true); this.context.localLife.set(true); }
  async connect(section?:'info') {
    if (this.busy) return;
    this.message = '';
    this.busy = true;
    try {
      const url = serverOrigin(this.server);
      await NativeStudio.openServer({url,section});
      this.server = url;
      void this.checkUpdate();
      try { localStorage.setItem(SERVER_KEY,url); } catch { /* Still usable this session. */ }
    } catch (error) {
      this.message = error instanceof Error ? error.message : 'Impossibile aprire il server.';
    } finally { this.busy = false; }
  }
}

function injectAndroidContext() {
  return inject(LIFE_CONTEXT) as LifeContext & {localLife:WritableSignal<boolean>};
}
