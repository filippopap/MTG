import { bootstrapApplication } from '@angular/platform-browser';
import { App } from './app/app.component';
import { appConfig } from './app/app.config';
import { isAndroidApp } from '@core/services/native-studio';
import { OfflineLife } from './app/features/life-counter/offline/offline-life.component';

if (isAndroidApp()) {
  document.querySelector('app-root')?.replaceWith(document.createElement('studio-android-home'));
  import('./app/features/android-home/android-home.component').then(({AndroidHome}) =>
    bootstrapApplication(AndroidHome)).catch(err => console.error(err));
} else if (location.pathname === '/offline-life') {
  document.title = 'Life Counter offline · MTG Deck Studio';
  document.querySelector('app-root')?.replaceWith(document.createElement('studio-offline-life'));
  bootstrapApplication(OfflineLife).catch(err => console.error(err));
} else {
  bootstrapApplication(App, appConfig).catch(err => console.error(err));
}
