# Modifiche 4.50.0

- Life counter: apertura a schermo intero dell'app, opzioni centrali, tap laterali ±1, long tap ±10, tap sul totale PV.
- Swipe per danno Commander per avversario e comandante; PV e danno aggiornati atomicamente, correzione e undo, soglia 21.
- Sfondo per singolo campo: colore o carta; mazzi personali e nome dei comandanti.
- Lancio animato D6/D20, vincitori e spareggio.
- Migrazione localStorage 4.49.0, nessuna modifica alle API, al database o al daemon.

## Verifiche locali

- 285 test Python superati; npm test, typecheck e build Angular superati.
- Chromium Router: regressioni desktop e touch, danni Commander, opzioni e valori iniziali dei select, dadi e persistenza superati.
- Chromium Editor superato.

## File

M = modificato; A = aggiunto. I file in web_dist sono generati dalla build.

| Stato | Percorso |
|---|---|
| M | `core/version.py` |
| M | `frontend/ARCHITECTURE.md` |
| A | `frontend/CHANGESET_4.50.0.md` |
| M | `frontend/package-lock.json` |
| M | `frontend/package.json` |
| M | `frontend/src/app/core/config/version.ts` |
| M | `frontend/src/app/core/services/life-counter.service.ts` |
| M | `frontend/src/app/core/services/studio.service.ts` |
| M | `frontend/src/app/features/life-counter/life-counter.component.css` |
| M | `frontend/src/app/features/life-counter/life-counter.component.html` |
| M | `frontend/src/app/features/life-counter/life-counter.component.ts` |
| M | `tests/test_angular_router_browser.py` |
| A | `web_dist/chunk-2XAJSDLD.js` |
| A | `web_dist/chunk-3ODEIXIB.js` |
| A | `web_dist/chunk-5KE4G5AL.js` |
| A | `web_dist/chunk-73GUXYSO.js` |
| A | `web_dist/chunk-A2OBWGK2.js` |
| A | `web_dist/chunk-DJUOM5BN.js` |
| A | `web_dist/chunk-E4RM47ZU.js` |
| A | `web_dist/chunk-EXIISBX2.js` |
| A | `web_dist/chunk-GT6ST5IN.js` |
| A | `web_dist/chunk-KKUW6FSE.js` |
| A | `web_dist/chunk-LD6SQ74Y.js` |
| A | `web_dist/chunk-OAVNYU43.js` |
| A | `web_dist/chunk-PVIIQSSL.js` |
| A | `web_dist/chunk-QKGJCHT4.js` |
| A | `web_dist/chunk-RQQ2IS5J.js` |
| A | `web_dist/chunk-TM2RSE2H.js` |
| A | `web_dist/chunk-UA66YUYT.js` |
| A | `web_dist/chunk-XU6BMH6M.js` |
| A | `web_dist/chunk-ZGHOZ2PJ.js` |
| M | `web_dist/index.html` |
| A | `web_dist/main-NVLKACUV.js` |

