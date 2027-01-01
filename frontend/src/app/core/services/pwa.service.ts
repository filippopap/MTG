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
      // Registration is best effort; application boot never depends on it.
      void navigator.serviceWorker.register('/studio-worker.js', { scope: '/', updateViaCache: 'none' }).catch(() => {});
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
        if (!this.disposed) this.availableVersion.set(health.version === VERSION ? null : health.version);
      }
    } catch { /* Temporary restart or offline: don't reload, retry next time. */ }
    finally { this.checking = false; }
  }

  reload(): void { window.location.reload(); }

  ngOnDestroy(): void {
    this.disposed = true;
    clearInterval(this.timer);
    window.removeEventListener('beforeinstallprompt', this.capture);
    window.removeEventListener('appinstalled', this.onInstalled);
    this.display.removeEventListener('change', this.onDisplay);
    document.removeEventListener('visibilitychange', this.onVisible);
  }
}
