# Release 4.63.0 — Ciclo di rilascio Android indipendente

- Web 4.63.0; Android resta 4.62.0. Build solo con versione Android più recente dell’APK pubblicato o primo APK mancante.
- Cache Gradle persistente, daemon, parallelismo limitato; verifica e firma sempre eseguite.
- Cancellazione cooperativa delle build superate e stato/tempo APK nello Stato server.
- Riavvio una tantum del supervisore dopo aggiornamento. Nessun artefatto compilato nel repository.

## Modificati

- `core/android_distribution.py`
- `core/version.py`
- `frontend/package-lock.json`
- `frontend/package.json`
- `frontend/src/app/core/config/version.ts`
- `frontend/src/app/features/android-home/android-home.component.ts`
- `frontend/src/app/layout/header/header.component.html`
- `frontend/src/app/layout/header/header.component.ts`
- `frontend/tests/android.cjs`
- `gestione/android_release.py`
- `gestione/release_process.py`
- `mobile/android/README.md`
- `mobile/android/prepare.cjs`
- `tests/test_android_release.py`
- `tests/test_release_process.py`
- `tests/test_server_profiles.py`
- `webapp/server.py`

## Aggiunti

- `docs/CHANGESET_4.63.0.md`
