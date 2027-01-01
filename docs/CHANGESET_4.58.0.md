# Release 4.58.0 — APK automatico e aggiornamenti Android

- Build APK facoltativa in background dopo health web positivo; firma stabile, verifica e pubblicazione atomica; nessuna build Git.
- Endpoint pubblici limitati a metadata/APK, aggiornamento Android con confronto versione e certificato, download dal menu hamburger.
- Un solo riavvio del supervisore per caricare il nuovo codice; abilitazione esplicita sul server con toolchain Android disponibile.

## File modificati
- `core/version.py`
- `frontend/package.json`
- `frontend/package-lock.json`
- `frontend/src/app/core/config/version.ts`
- `frontend/src/app/core/services/native-studio.ts`
- `frontend/src/app/features/android-home/android-home.component.ts`
- `frontend/src/app/features/android-home/android-home.component.html`
- `frontend/src/app/layout/header/header.component.ts`
- `frontend/src/app/layout/header/header.component.html`
- `frontend/tests/android.cjs`
- `frontend/ARCHITECTURE.md`
- `gestine/auto_restart.py`
- `mobile/android/package.json`
- `mobile/android/package-lock.json`
- `mobile/android/native/NativeStudioPlugin.java`
- `mobile/android/README.md`
- `webapp/server.py`
- `tests/test_web_server.py`
- `tests/test_angular_router_browser.py`

## File aggiunti
- `core/android_distribution.py`
- `gestine/android_release.py`
- `frontend/src/app/core/services/android-updates.ts`
- `tests/test_android_release.py`
- `docs/CHANGESET_4.58.0.md`
