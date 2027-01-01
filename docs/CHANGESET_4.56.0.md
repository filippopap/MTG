# Release 4.56.0 — mobile e tavolo di prova

- Life Counter online/offline: schermo acceso, vibrazione opzionale, fullscreen nativo su richiesta (dipendente dal browser).
- Mano: sovrapposizione adattiva, navigazione per UID, accesso Sfoglia mano.
- Nessun cambiamento a daemon, database, API, worker o processo di build. Nessun artefatto compilato.

## File modificati

- `core/version.py`
- `frontend/package.json`
- `frontend/package-lock.json`
- `frontend/src/app/core/config/version.ts`
- `frontend/src/app/features/life-counter/life-counter.component.ts`
- `frontend/src/app/features/life-counter/life-counter.component.html`
- `frontend/src/app/features/life-counter/life-counter.component.css`
- `frontend/src/app/features/practice/practice.component.ts`
- `frontend/src/app/features/practice/practice.component.html`
- `frontend/src/styles/05-practice-board.css`
- `frontend/ARCHITECTURE.md`
- `tests/test_angular_browser.py`
- `tests/test_angular_router_browser.py`

## File aggiunti

- `frontend/src/app/core/services/life-device.service.ts`
- `frontend/tests/life-device.cjs`
- `docs/CHANGESET_4.56.0.md`
