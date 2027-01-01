# 4.53.0 — interfaccia responsive e chiusura finestre

- Header adattivo, azioni account/Esci entro il viewport, testi lunghi e toolbar a capo senza eliminare lo scroll interno delle tabelle.
- Modali centrate e contenute nel viewport con safe area; X comune (42/44 px), testata sempre visibile, corpo scrollabile. Dettagli editor/ricerca espansi, menu contestuali, identità colore e Life Counter.
- Nessuna modifica alle API, ai dati o al daemon; nessuna build committata.
- Verificati localmente: 286 test Python sui sorgenti, npm test, typecheck TypeScript, controllo template Angular senza emissione. Regressioni Chromium aggiunte al gate Router/Editor; da eseguire nella release isolata. Il browser locale non era disponibile.

## File (21)

| Stato | Percorso |
|---|---|
| M | `core/version.py` |
| A | `docs/CHANGESET_4.53.0.md` |
| M | `frontend/ARCHITECTURE.md` |
| M | `frontend/package-lock.json` |
| M | `frontend/package.json` |
| M | `frontend/src/app/core/config/version.ts` |
| M | `frontend/src/app/features/decks/editor/editor.component.html` |
| M | `frontend/src/app/features/life-counter/life-counter.component.css` |
| M | `frontend/src/app/features/life-counter/life-counter.component.html` |
| M | `frontend/src/app/features/research/research.component.html` |
| M | `frontend/src/app/features/typical/typical.component.html` |
| M | `frontend/src/app/layout/header/header.component.html` |
| M | `frontend/src/app/shared/components/card-details/card-details.component.html` |
| M | `frontend/src/app/shared/components/context-menu/context-menu.component.html` |
| M | `frontend/src/app/shared/components/context-menu/context-menu.component.ts` |
| M | `frontend/src/app/shared/dialogs/dialog-host/dialog-host.component.html` |
| M | `frontend/src/index.html` |
| M | `frontend/src/styles.css` |
| A | `frontend/src/styles/11-responsive-windows.css` |
| M | `tests/test_angular_router_browser.py` |
| M | `tests/test_editor_features_browser.py` |

