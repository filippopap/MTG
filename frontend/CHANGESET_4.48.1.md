# Modifiche 4.48.1

- Rimossa la barra di selezione multipla; Ctrl+click per selezionare/deselezionare carte, azioni dal menu contestuale.
- Commander: `Migliora mazzo` a 100 carte totali (Main + Commander), `Taglia (X) carte` oltre 100; sotto 100 miglioramento disabilitato. Comportamento Brawl invariato per i tagli.
- Nessuna modifica alle API, al database o al daemon.

## Verifiche

- 271 test Python superati.
- Test frontend, typecheck e build Angular superati.
- Regressioni Chromium Router e Editor superate separatamente con Chromium funzionante (l'eseguibile di sistema era assente).

## File del commit

M = modificato, A = aggiunto. I file `web_dist/` sono generati dalla build Angular.

| Stato | Percorso |
|---|---|
| M | `core/version.py` |
| M | `frontend/ARCHITECTURE.md` |
| A | `frontend/CHANGESET_4.48.1.md` |
| M | `frontend/package-lock.json` |
| M | `frontend/package.json` |
| M | `frontend/src/app/core/config/version.ts` |
| M | `frontend/src/app/features/decks/editor/editor.component.html` |
| M | `frontend/src/app/features/decks/editor/editor.component.ts` |
| M | `frontend/src/app/shared/components/card-list/card-list.component.ts` |
| M | `frontend/src/styles/02-layout-and-editor.css` |
| M | `GUIDA_ESECUZIONE.md` |
| M | `tests/test_editor_features_browser.py` |
| A | `web_dist/chunk-2AMXKVQA.js` |
| A | `web_dist/chunk-2GA5C44B.js` |
| A | `web_dist/chunk-3ETAI7H2.js` |
| A | `web_dist/chunk-3M6UTXSA.js` |
| A | `web_dist/chunk-4ZGOTKBS.js` |
| A | `web_dist/chunk-5CDCO6Q4.js` |
| A | `web_dist/chunk-6F5Y4SUL.js` |
| A | `web_dist/chunk-CRS3GFXQ.js` |
| A | `web_dist/chunk-EFA5QIFJ.js` |
| A | `web_dist/chunk-J75E3TP5.js` |
| A | `web_dist/chunk-LZZRS7E3.js` |
| A | `web_dist/chunk-NTMKG3WY.js` |
| A | `web_dist/chunk-QMWOSQ3Q.js` |
| A | `web_dist/chunk-S5KR7MT5.js` |
| A | `web_dist/chunk-VRKBJXIX.js` |
| A | `web_dist/chunk-WIMLDMJR.js` |
| M | `web_dist/index.html` |
| A | `web_dist/main-C435EFC2.js` |
| A | `web_dist/styles-H735AXKJ.css` |
