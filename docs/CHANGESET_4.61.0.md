# Release 4.61.0 — Download Android tramite QR

- QR nella web app desktop e mobile e nella UI Tkinter; link stabile all'ultimo APK verificato.
- Nessun servizio esterno di generazione QR; nessun indirizzo localhost inutilizzabile dal telefono.
- Nuova dipendenza Python qrcode, installata anche dall'avvio desktop.
- Test e documentazione; nessuna build o configurazione privata committata.

## Modificati

- `core/android_distribution.py`
- `core/version.py`
- `desktop/studio.py`
- `frontend/package-lock.json`
- `frontend/package.json`
- `frontend/src/app/core/config/version.ts`
- `frontend/src/app/layout/header/header.component.html`
- `frontend/src/app/layout/header/header.component.ts`
- `gestione/Avvia.bat`
- `mobile/android/README.md`
- `mobile/android/package-lock.json`
- `mobile/android/package.json`
- `requirements.txt`
- `tests/test_angular_router_browser.py`
- `tests/test_web_server.py`
- `webapp/server.py`

## Aggiunti

- `desktop/android_download.py`
- `docs/CHANGESET_4.61.0.md`
- `tests/test_android_qr.py`
