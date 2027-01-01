# Release 4.57.0 — Capacitor Android e sidebar mobile

- Un'unica base Angular. Home nativa, server HTTPS nella WebView isolata, Life Counter offline condiviso, feedback/schermo acceso nativi.
- Preparazione del progetto Android da bundle già verificato; nessuna build o chiave firmata in Git. Daemon e API invariati.
- Menu hamburger sotto 900 px con azioni header, X, backdrop ed Escape.

## File modificati

- `.dockerignore`
- `.gitignore`
- `core/version.py`
- `frontend/package.json`
- `frontend/package-lock.json`
- `frontend/ARCHITECTURE.md`
- `frontend/src/main.ts`
- `frontend/src/app/core/config/version.ts`
- `frontend/src/app/core/services/life-context.ts`
- `frontend/src/app/core/services/life-device.service.ts`
- `frontend/src/app/features/life-counter/life-counter.component.html`
- `frontend/src/app/layout/header/header.component.ts`
- `frontend/src/app/layout/header/header.component.html`
- `frontend/src/styles/11-responsive-windows.css`
- `frontend/tests/life-device.cjs`
- `tests/test_angular_router_browser.py`

## File aggiunti

- `docs/CHANGESET_4.57.0.md`
- `frontend/src/app/core/services/native-studio.ts`
- `frontend/src/app/features/android-home/android-home.component.ts`
- `frontend/src/app/features/android-home/android-home.component.html`
- `frontend/src/app/features/android-home/android-home.component.css`
- `frontend/tests/android.cjs`
- `mobile/android/package.json`
- `mobile/android/package-lock.json`
- `mobile/android/capacitor.config.json`
- `mobile/android/prepare.cjs`
- `mobile/android/README.md`
- `mobile/android/native/AndroidManifest.xml`
- `mobile/android/native/MainActivity.java`
- `mobile/android/native/NativeStudioPlugin.java`
- `mobile/android/native/ServerActivity.java`
