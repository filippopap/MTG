# Modifiche 4.49.0

- Barra di stato di altezza fissa (36 px); spinner da 12 px.
- Monitor Attività: richieste API, catalogo, immagini e analisi automatiche/batch; separazione per accesso ai mazzi e account.
- Power provvisorio: indicazioni di attesa, errore e verifica manuale.
- Life counter: dashboard, tab, URL dedicato; 2–6 giocatori, 20/30/40 PV, nomi, ±1/5, undo, modalità schermo intero e persistenza locale.
- Nessuna modifica al database, al daemon o al tavolo di prova.

## Verifiche locali

- 284 test Python preesistenti + nuovo test API attività superati.
- npm test, typecheck e build Angular superati.
- Regressione Chromium Router, incluse nuove verifiche Life counter e Attività, superata.

## File del commit

M = modificato, A = aggiunto. I file `web_dist/` sono artefatti generati; i bundle storici restano invariati.

| Stato | Percorso |
|---|---|
| M | `core/version.py` |
| M | `frontend/ARCHITECTURE.md` |
| A | `frontend/CHANGESET_4.49.0.md` |
| M | `frontend/package-lock.json` |
| M | `frontend/package.json` |
| M | `frontend/src/app/app.routes.ts` |
| M | `frontend/src/app/core/config/version.ts` |
| M | `frontend/src/app/core/routing/route-paths.ts` |
| A | `frontend/src/app/core/services/activity.service.ts` |
| A | `frontend/src/app/core/services/life-counter.service.ts` |
| M | `frontend/src/app/core/services/studio.service.ts` |
| M | `frontend/src/app/features/dashboard/dashboard.component.ts` |
| M | `frontend/src/app/features/decks/analysis/deck-analysis.component.html` |
| M | `frontend/src/app/features/decks/deck-browser/deck-browser.component.html` |
| M | `frontend/src/app/features/decks/editor/editor.component.html` |
| M | `frontend/src/app/features/decks/improve-deck/improve-deck.component.html` |
| M | `frontend/src/app/features/decks/statistics/statistics.component.html` |
| A | `frontend/src/app/features/life-counter/life-counter.component.css` |
| A | `frontend/src/app/features/life-counter/life-counter.component.html` |
| A | `frontend/src/app/features/life-counter/life-counter.component.ts` |
| M | `frontend/src/app/layout/navigation/navigation.component.html` |
| M | `frontend/src/app/layout/status/status.component.html` |
| M | `frontend/src/styles/01-base.css` |
| M | `services/auto_bracket.py` |
| M | `tests/test_angular_browser.py` |
| M | `tests/test_angular_router_browser.py` |
| A | `tests/test_activity.py` |
| A | `web_dist/chunk-6RAHA3OQ.js` |
| A | `web_dist/chunk-CCG3HRCW.js` |
| A | `web_dist/chunk-DL4PCJZC.js` |
| A | `web_dist/chunk-EUVYBR3U.js` |
| A | `web_dist/chunk-I7VZUTCY.js` |
| A | `web_dist/chunk-JRU7DZHM.js` |
| A | `web_dist/chunk-L5KZ64YB.js` |
| A | `web_dist/chunk-MTI47IEE.js` |
| A | `web_dist/chunk-PQEDAE47.js` |
| A | `web_dist/chunk-PR7UELVQ.js` |
| A | `web_dist/chunk-PZQLHWRA.js` |
| A | `web_dist/chunk-T22AFCE4.js` |
| A | `web_dist/chunk-T234GSGZ.js` |
| A | `web_dist/chunk-TN52AD3E.js` |
| A | `web_dist/chunk-VQQOF4WP.js` |
| A | `web_dist/chunk-X5SWV7F2.js` |
| A | `web_dist/chunk-Z3VE2EJ3.js` |
| M | `web_dist/index.html` |
| A | `web_dist/main-PI5BX7XC.js` |
| A | `web_dist/styles-EPOGPXCL.css` |
| M | `webapp/server.py` |

