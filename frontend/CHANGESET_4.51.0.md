# Modifiche 4.51.0

- Life counter: danni ricevuti anche dal proprio comandante, indipendentemente da chi lo controlla.
- Inserimento manuale di uno o due comandanti per ogni giocatore, anche senza accesso o mazzo salvato.
- Danni generici preesistenti non attribuiti: esclusi dalla soglia di 21 dopo identificazione dei comandanti; attribuzione per singola carta senza nuova perdita di PV.
- Conservazione della partita e undo; nessuna modifica a database, API o daemon.

## Verifiche locali

- 285 test Python, npm test, typecheck e build Angular superati.
- Chromium Router: danni da proprio comandante, Partner distinti, attribuzione pregressa, persistenza e undo superati.
- Chromium Editor verificato.

## File

M = modificato; A = aggiunto. I file in web_dist sono prodotti dalla build.

| Stato | Percorso |
|---|---|
| M | `core/version.py` |
| M | `frontend/ARCHITECTURE.md` |
| A | `frontend/CHANGESET_4.51.0.md` |
| M | `frontend/package-lock.json` |
| M | `frontend/package.json` |
| M | `frontend/src/app/core/config/version.ts` |
| M | `frontend/src/app/core/services/life-counter.service.ts` |
| M | `frontend/src/app/features/life-counter/life-counter.component.css` |
| M | `frontend/src/app/features/life-counter/life-counter.component.html` |
| M | `frontend/src/app/features/life-counter/life-counter.component.ts` |
| M | `tests/test_angular_router_browser.py` |
| A | `web_dist/chunk-3YE2HFMB.js` |
| A | `web_dist/chunk-3ZZIJEL6.js` |
| A | `web_dist/chunk-65PA3QIM.js` |
| A | `web_dist/chunk-66EIPX3F.js` |
| A | `web_dist/chunk-7UD6IMA2.js` |
| A | `web_dist/chunk-KSEES2VA.js` |
| A | `web_dist/chunk-LXVJL2UP.js` |
| A | `web_dist/chunk-PS2P7AEV.js` |
| A | `web_dist/chunk-PZV7PFZJ.js` |
| A | `web_dist/chunk-QUJD2HZJ.js` |
| A | `web_dist/chunk-TITWZ5X4.js` |
| A | `web_dist/chunk-U5LCFPOC.js` |
| A | `web_dist/chunk-V6L3HBDE.js` |
| A | `web_dist/chunk-VFAUQ7GF.js` |
| A | `web_dist/chunk-VJNA2B3O.js` |
| A | `web_dist/chunk-WWYSBUHS.js` |
| A | `web_dist/chunk-YCPYY33X.js` |
| M | `web_dist/index.html` |
| A | `web_dist/main-O22ZMXV4.js` |

