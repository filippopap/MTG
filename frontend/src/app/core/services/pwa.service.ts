import { Injectable, OnDestroy, signal } from '@angular/core';
import { VERSION } from '@core/config/version';

interface InstallPrompt extends Event {
  prompt(): Promise<unknown>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
}

/** Installation and version notification only; never reloads a running session. */
@Injectable({ providedIn: 'root' })
export class PwaService implements OnDestroy {
  private installPrompt: InstallPrompt | null = null;
  private readonly display = window.matchMedia('(display-mode: standalone), (display-mode: fullscreen), (display-mode: minimal-ui)');
  readonly installed = signal(this.display.matches || (navigator as Navigator & { standalone?: boolean }).standalone === true);
  readonly secure = window.isSecureContext;
  readonly availableVersion = signal<string | null>(null);
  readonly lifeOffline = signal<'pending'|'ready'|'unavailable'>('pending');
  private preparing = false;
  private prepareGeneration = 0;
  private readonly onController = () => {this.preparing=false;void this.prepareLife();};
  private preparedVersion: string | null = null;
  private timer?: ReturnType<typeof setInterval>;
  private checking = false;
  private disposed = false;

  private readonly capture = (event: Event) => {
    event.preventDefault();
    this.installPrompt = event as InstallPrompt;
  };
  private readonly onInstalled = () => {
    this.installPrompt = null;
    this.installed.set(true);
  };
  private readonly onDisplay = () => this.installed.set(this.display.matches);
  private readonly onVisible = () => { if (!document.hidden) void this.checkVersion(); };

  constructor() {
    window.addEventListener('beforeinstallprompt', this.capture);
    window.addEventListener('appinstalled', this.onInstalled);
    this.display.addEventListener('change', this.onDisplay);
    document.addEventListener('visibilitychange', this.onVisible);
    if (this.secure && 'serviceWorker' in navigator) {
      navigator.serviceWorker.addEventListener('controllerchange',this.onController);
      // Registration is best effort; application boot never depends on it.
      void navigator.serviceWorker.register('/studio-worker.js', { scope: '/', updateViaCache: 'none' }).then(()=>this.prepareLife()).catch(()=>this.lifeOffline.set('unavailable'));
    } else {
      this.lifeOffline.set('unavailable');
    }
    this.timer = setInterval(this.onVisible, 60_000);
    void this.checkVersion();
  }

  /** Must be called directly from a click, before any asynchronous work. */
  async install(): Promise<boolean> {
    const prompt = this.installPrompt;
    if (!prompt) return false;
    this.installPrompt = null;
    try {
      await prompt.prompt();
      await prompt.userChoice;
      return true;
    } catch { return false; }
  }

  private async checkVersion(): Promise<void> {
    if (this.checking || this.disposed) return;
    this.checking = true;
    try {
      const response = await fetch('/api/health', { cache: 'no-store', credentials: 'same-origin', signal: AbortSignal.timeout(8000) });
      if (!response.ok) return;
      const health = await response.json();
      if (health.status === 'ok' && typeof health.version === 'string') {
        // A rollback is also a version change; do not assume monotonically increasing versions.
        if (!this.disposed) {
          this.availableVersion.set(health.version === VERSION ? null : health.version);
          if(this.secure && 'serviceWorker' in navigator && this.preparedVersion!==health.version)void this.prepareLife();
        }
      }
    } catch { /* Temporary restart or offline: don't reload, retry next time. */ }
    finally { this.checking = false; }
  }

  async prepareLife(): Promise<void> {
    if(this.preparing||!this.secure||!('serviceWorker' in navigator))return;
    this.preparing=true;
    const generation=++this.prepareGeneration;
    if(this.lifeOffline()!=='ready')this.lifeOffline.set('pending');
    try {
      const worker=await Promise.race([navigator.serviceWorker.ready,new Promise<never>((_,reject)=>setTimeout(()=>reject(Error('worker timeout')),10000))]);
      if(!worker.active||generation!==this.prepareGeneration)throw Error('Worker non attivo');
      const result=await new Promise<any>((resolve,reject)=>{
        const channel=new MessageChannel(),timer=setTimeout(()=>{channel.port1.close();reject(Error('timeout'));},90000);
        channel.port1.onmessage=event=>{clearTimeout(timer);channel.port1.close();resolve(event.data);};
        worker.active!.postMessage({type:'PREPARE_LIFE_OFFLINE'},[channel.port2]);
      });
      if(generation!==this.prepareGeneration||this.disposed)return;
      this.lifeOffline.set(result.ready?'ready':'unavailable');
      this.preparedVersion=result.version||null;
      if(result.ready && navigator.storage?.persist)void navigator.storage.persist().catch(()=>false);
    }catch{if(generation===this.prepareGeneration&&this.lifeOffline()!=='ready')this.lifeOffline.set('unavailable');}
    finally{if(generation===this.prepareGeneration)this.preparing=false;}
  }

  reload(): void { window.location.reload(); }

  ngOnDestroy(): void {
    this.disposed = true;
    if('serviceWorker' in navigator)navigator.serviceWorker.removeEventListener('controllerchange',this.onController);
    clearInterval(this.timer);
    window.removeEventListener('beforeinstallprompt', this.capture);
    window.removeEventListener('appinstalled', this.onInstalled);
    this.display.removeEventListener('change', this.onDisplay);
    document.removeEventListener('visibilitychange', this.onVisible);
  }
}
