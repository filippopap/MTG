import { Injectable, OnDestroy, signal } from '@angular/core';
import { isAndroidApp, NativeStudio } from '@core/services/native-studio';

const key = 'mtg-life-device-v1';
type WakeState = 'active'|'off'|'waiting'|'unavailable'|'denied';

@Injectable()
export class LifeDeviceService implements OnDestroy {
  private prefs = this.read();
  readonly wakeEnabled = signal(this.prefs.wake);
  readonly hapticEnabled = signal(this.prefs.haptic);
  readonly wakeState = signal<WakeState>('waiting');
  private readonly native = isAndroidApp();
  private nativeGeneration = 0;
  readonly wakeSupported = this.native || window.isSecureContext && !!navigator.wakeLock;
  readonly hapticSupported = this.native || typeof navigator.vibrate === 'function';
  readonly fullscreenSupported = !!document.fullscreenEnabled && typeof document.documentElement.requestFullscreen === 'function';
  readonly fullscreen = signal(!!document.fullscreenElement);
  readonly fullscreenMessage = signal('');
  private lock?: WakeLockSentinel;
  private pending = false;
  private destroyed = false;
  private ownedFullscreen = false;

  constructor() {
    document.addEventListener('visibilitychange', this.visibility);
    document.addEventListener('fullscreenchange', this.fullscreenChanged);
    void this.syncWake();
  }
  private read() {
    try {
      const value = JSON.parse(localStorage.getItem(key) || '{}');
      return {wake: value.wake !== false, haptic: value.haptic !== false};
    } catch { return {wake:true,haptic:true}; }
  }
  private save() {
    try { localStorage.setItem(key, JSON.stringify({wake:this.wakeEnabled(),haptic:this.hapticEnabled()})); }
    catch { /* Preferences still work until the app closes. */ }
  }
  setWake(enabled: boolean) {
    this.wakeEnabled.set(enabled); this.save(); void this.syncWake();
  }
  setHaptic(enabled: boolean) {
    this.hapticEnabled.set(enabled); this.save();
  }
  feedback(ms = 15) {
    if (!this.destroyed && this.hapticEnabled() && this.hapticSupported) {
      if(this.native){void NativeStudio.feedback({long:ms>=30}).catch(()=>undefined);return;}
      try { navigator.vibrate(ms); } catch { /* Optional hardware feature. */ }
    }
  }
  private visibility = () => { void this.syncWake(); };
  private fullscreenChanged = () => {
    this.fullscreen.set(!!document.fullscreenElement);
    if (!document.fullscreenElement) this.ownedFullscreen = false;
  };
  async syncWake() {
    if(this.native){
      const generation=++this.nativeGeneration;
      const enabled=!this.destroyed&&this.wakeEnabled()&&document.visibilityState==='visible';
      try {
        await NativeStudio.keepAwake({enabled});
        if(generation===this.nativeGeneration)this.wakeState.set(enabled?'active':this.wakeEnabled()?'waiting':'off');
      } catch {
        if(generation===this.nativeGeneration)this.wakeState.set(enabled?'denied':this.wakeEnabled()?'waiting':'off');
      }
      return;
    }
    if (this.destroyed || !this.wakeEnabled() || document.visibilityState !== 'visible') {
      const previous = this.lock; this.lock = undefined;
      this.wakeState.set(this.wakeEnabled() ? 'waiting' : 'off');
      try { await previous?.release(); } catch { /* Already released. */ }
      return;
    }
    if (!this.wakeSupported) { this.wakeState.set('unavailable'); return; }
    if (this.lock && !this.lock.released || this.pending) return;
    this.pending = true; this.wakeState.set('waiting');
    try {
      const lock = await navigator.wakeLock.request('screen');
      if (this.destroyed || !this.wakeEnabled() || document.visibilityState !== 'visible') {
        await lock.release(); return;
      }
      this.lock = lock;
      this.wakeState.set(lock.released ? 'waiting' : 'active');
      lock.addEventListener('release', () => {
        if (this.lock === lock) {
          this.lock = undefined;
          this.wakeState.set(this.wakeEnabled() ? 'waiting' : 'off');
        }
      }, {once:true});
    } catch {
      if (!this.destroyed && this.wakeEnabled() && document.visibilityState === 'visible') this.wakeState.set('denied');
    } finally { this.pending = false; }
  }
  async toggleFullscreen() {
    this.fullscreenMessage.set('');
    if (!this.fullscreenSupported) { this.fullscreenMessage.set('Schermo intero nativo non disponibile in questo browser.'); return; }
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else {
        await document.documentElement.requestFullscreen();
        this.ownedFullscreen = true;
        if (this.destroyed) await document.exitFullscreen();
      }
    } catch { this.fullscreenMessage.set('Il browser non ha consentito il passaggio a schermo intero.'); }
  }
  ngOnDestroy() {
    this.destroyed = true;
    document.removeEventListener('visibilitychange', this.visibility);
    document.removeEventListener('fullscreenchange', this.fullscreenChanged);
    void this.syncWake();
    if (this.ownedFullscreen && document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
  }
}
