import { Component, ElementRef, HostListener, inject, signal, TemplateRef, ViewChild } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { AndroidDownloadRequest } from '@core/services/android-download-request.service';
import { AndroidRelease, apkPath } from '@core/services/android-updates';
import { PwaService } from '@core/services/pwa.service';
import { Studio } from '@core/services/studio.service';
import { AccountProfile } from '@features/auth/profile/profile.component';
import { CommonModule } from '@angular/common';
@Component({
  selector: 'studio-header-shell',
  standalone: true,
  imports: [CommonModule, AccountProfile],
  templateUrl: './header.component.html',
  styles: [':host { display: contents; }']
})
export class StudioHeader {
  readonly ui = inject(Studio);
  readonly pwa = inject(PwaService);
  readonly compact = signal(window.matchMedia('(max-width: 899px)').matches);
  readonly menuOpen = signal(false);
  @ViewChild('drawer') drawer?: ElementRef<HTMLDialogElement>;
  @ViewChild('androidTpl', {static:true}) androidTpl!: TemplateRef<any>;
  constructor() {
    inject(AndroidDownloadRequest).opened.pipe(takeUntilDestroyed()).subscribe(() => {
      if (this.androidTpl) void this.showAndroid(this.androidTpl);
    });
  }
  @HostListener('window:resize') resize() {
    const compact=window.matchMedia('(max-width: 899px)').matches;
    if(!compact&&this.menuOpen())this.closeMenu();
    this.compact.set(compact);
  }
  openMenu() {const dialog=this.drawer?.nativeElement;if(dialog&&!dialog.open){dialog.showModal();this.menuOpen.set(true);}}
  closeMenu() {this.drawer?.nativeElement.close();this.menuOpen.set(false);}
  backdropClick(event:MouseEvent) {if(event.target===this.drawer?.nativeElement)this.closeMenu();}
  actionClick(event:MouseEvent) {if(event.target instanceof Element&&event.target.closest('button'))this.closeMenu();}

  readonly androidApkPath=apkPath;
  readonly qrAvailable=signal<boolean|null>(null);
  async showAndroid(template:TemplateRef<any>){
    this.qrAvailable.set(null);
    this.ui.open('App Android',template,{loading:true});
    const dialog=this.ui.dialogs().at(-1);
    try {
      const response=await fetch('/api/android/latest',{cache:'no-store',signal:AbortSignal.timeout(8000)});
      if(!response.ok)throw Error('APK non disponibile');
      const release:AndroidRelease=await response.json();
      if(dialog&&this.ui.dialogs().includes(dialog))this.ui.dialogs.update(list=>list.map(d=>d===dialog?{...d,data:release}:d));
    }catch{
      if(dialog&&this.ui.dialogs().includes(dialog))this.ui.dialogs.update(list=>list.map(d=>d===dialog?{...d,data:{error:true}}:d));
    }
  }
  async installApp(template: TemplateRef<any>) {
    if (!await this.pwa.install()) this.ui.open('Installa applicazione', template);
  }
  readonly androidStates: Record<string,string> = {
    disabled:'Disabilitata', ready:'APK aggiornato', queued:'In attesa',
    building:'Generazione in corso', failed:'Generazione fallita · nuovo tentativo automatico',
    cancelled:'Build superata o annullata', interrupted:'Generazione interrotta'
  };
  showServer(template: TemplateRef<any>) {
    this.ui.run(async () => {
      this.ui.open('Stato server', template, await this.ui.api('/server/status'));
      let dialog = this.ui.dialogs().at(-1);
      const refresh = async () => {
        if (!dialog || !this.ui.dialogs().includes(dialog)) return;
        try {
          const data = await this.ui.api('/server/status');
          if (!this.ui.dialogs().includes(dialog)) return;
          const previous = dialog;
          dialog = {...dialog, data};
          this.ui.dialogs.update(list => list.map(d => d === previous ? dialog! : d));
        } catch { /* Leave last known status available. */ }
        if (dialog && this.ui.dialogs().includes(dialog)) setTimeout(refresh,5000);
      };
      setTimeout(refresh,5000);
    });
  }
}
