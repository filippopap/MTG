# Release 4.62.0 — Icone ufficiali, QR e log Android

- Icone originali fornite dall’utente, risorse PWA e launcher Android adattivo, logo desktop/web.
- Pulsante Scarica APK (QR) esplicito in Dashboard e nel desktop; stato anche senza APK.
- Correzione Unicode nei log Android su Windows, con test di regressione cp1252.
- Nessuna build, chiave o configurazione privata committata. Verifica completa e build riservate al daemon.

## Modificati

- `core/version.py`
- `desktop/studio.py`
- `frontend/package-lock.json`
- `frontend/package.json`
- `frontend/public/icons/icon-192.png`
- `frontend/public/icons/icon-512.png`
- `frontend/public/manifest.webmanifest`
- `frontend/src/app/core/config/version.ts`
- `frontend/src/app/features/android-home/android-home.component.html`
- `frontend/src/app/features/dashboard/dashboard.component.html`
- `frontend/src/app/features/dashboard/dashboard.component.ts`
- `frontend/src/app/features/info/info.component.html`
- `frontend/src/app/layout/header/header.component.html`
- `frontend/src/app/layout/header/header.component.ts`
- `frontend/src/index.html`
- `frontend/src/styles/01-base.css`
- `frontend/tests/android.cjs`
- `frontend/tests/pwa.cjs`
- `gestione/android_release.py`
- `gestione/release_process.py`
- `gestione/verify_release.py`
- `mobile/android/README.md`
- `mobile/android/native/AndroidManifest.xml`
- `mobile/android/package-lock.json`
- `mobile/android/package.json`
- `mobile/android/prepare.cjs`
- `tests/test_android_release.py`
- `tests/test_angular_router_browser.py`

## Aggiunti

- `assets/branding/mtg-deck-studio-transparent.webp`
- `assets/branding/mtg-deck-studio.webp`
- `docs/CHANGESET_4.62.0.md`
- `frontend/public/icons/apple-touch-icon.png`
- `frontend/public/icons/brand-96.png`
- `frontend/public/icons/maskable-192.png`
- `frontend/public/icons/maskable-512.png`
- `frontend/public/icons/studio.ico`
- `frontend/src/app/core/services/android-download-request.service.ts`
- `gestione/generate_brand_icons.py`
- `mobile/android/native/res/drawable-nodpi/studio_launcher_foreground.png`
- `mobile/android/native/res/mipmap-anydpi-v26/studio_launcher.xml`
- `mobile/android/native/res/mipmap-hdpi/studio_launcher.png`
- `mobile/android/native/res/mipmap-mdpi/studio_launcher.png`
- `mobile/android/native/res/mipmap-xhdpi/studio_launcher.png`
- `mobile/android/native/res/mipmap-xxhdpi/studio_launcher.png`
- `mobile/android/native/res/mipmap-xxxhdpi/studio_launcher.png`
- `mobile/android/native/res/values/studio_brand.xml`
- `mobile/android/native/res/values/styles.xml`
- `tests/test_brand_assets.py`
