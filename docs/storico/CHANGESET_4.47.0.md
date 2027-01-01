# MTG Deck Studio 4.47.0 — changeset

Base: 4.46.0 (b1c6e949bb1222df13aaceb736281cbebcad6d5f).

## Funzionalità

- Angular Router 20.3, URL distinti per tutte le sezioni, lazy loading, guard sessione/ruolo e ritorno al percorso richiesto dopo login.
- Editor con ID nel percorso, caricamento diretto e cambio istanza per ID diverso.
- Un unico tavolo montato nella shell, nascosto fuori dalla route pratica. Cronologia browser e pulsanti avanti/indietro allineati; logout/cambio account resetta il tavolo. Il refresh completo non è un salvataggio della partita.
- Flask serve gli URL SPA esplicitamente ammessi; 404 API e asset mancanti invariati. Nessuna migrazione DB.
- Guida operativa completa: [GUIDA_ESECUZIONE.md](../GUIDA_ESECUZIONE.md).

## Verifiche eseguite

- npm test: 38 componenti standalone, 10 verifiche probabilità, 8 verifiche tag.
- npm run typecheck e npm run build: riusciti, CSS e polyfills invariati.
- tests/test_angular_router_browser.py: Flask e Chromium reali, DB SQLite temporaneo e API esterne simulate; URL diretti, login/returnUrl, editor per ID, avanti/indietro toolbar e browser, stessa istanza tavolo e carte in mano conservate, logout e protezione admin, assenza di errori JS.
- tests.test_server_profiles e tests.test_auto_restart: 11 test riusciti.
- Non eseguiti sul PC Windows dell'utente; nessuna modifica a dati personali o configurazione locale.

## File toccati (43)

A = aggiunto, M = modificato. Nessun file rimosso; i bundle storici restano nel repository e non sono referenziati dall'index corrente.

| Stato | Percorso |
|---|---|
| M | `core/version.py` |
| M | `frontend/ARCHITECTURE.md` |
| A | `frontend/CHANGESET_4.47.0.md` |
| M | `frontend/package-lock.json` |
| M | `frontend/package.json` |
| M | `frontend/src/app/app.component.html` |
| M | `frontend/src/app/app.component.ts` |
| A | `frontend/src/app/app.config.ts` |
| A | `frontend/src/app/app.routes.ts` |
| M | `frontend/src/app/core/config/version.ts` |
| A | `frontend/src/app/core/routing/route-paths.ts` |
| A | `frontend/src/app/core/routing/router-history.service.ts` |
| A | `frontend/src/app/core/routing/studio-route-reuse.strategy.ts` |
| A | `frontend/src/app/core/routing/studio-route.guard.ts` |
| M | `frontend/src/app/core/services/studio.service.ts` |
| M | `frontend/src/app/features/decks/deck-browser/deck-browser.component.ts` |
| A | `frontend/src/app/features/practice/practice-route/practice-route.component.html` |
| A | `frontend/src/app/features/practice/practice-route/practice-route.component.ts` |
| M | `frontend/src/main.ts` |
| A | `GUIDA_ESECUZIONE.md` |
| A | `tests/test_angular_router_browser.py` |
| M | `web_dist/3rdpartylicenses.txt` |
| A | `web_dist/chunk-2OJFZVDJ.js` |
| A | `web_dist/chunk-2P25SOLW.js` |
| A | `web_dist/chunk-BLQU4RSS.js` |
| A | `web_dist/chunk-JYOOQYRK.js` |
| A | `web_dist/chunk-KSI3ONM7.js` |
| A | `web_dist/chunk-M2K6EOT5.js` |
| A | `web_dist/chunk-MY3BEPHB.js` |
| A | `web_dist/chunk-NLHSRNLF.js` |
| A | `web_dist/chunk-OJKPFU7M.js` |
| A | `web_dist/chunk-PHWTWIOF.js` |
| A | `web_dist/chunk-RJNXNWCA.js` |
| A | `web_dist/chunk-RZ57RKZA.js` |
| A | `web_dist/chunk-T6F2EDEX.js` |
| A | `web_dist/chunk-UNX767LM.js` |
| A | `web_dist/chunk-XK3DESV6.js` |
| A | `web_dist/chunk-Y75OWGR3.js` |
| A | `web_dist/chunk-YMYHZ4VO.js` |
| A | `web_dist/chunk-YW2IRZ7L.js` |
| M | `web_dist/index.html` |
| A | `web_dist/main-5GACZIAQ.js` |
| M | `webapp/server.py` |
