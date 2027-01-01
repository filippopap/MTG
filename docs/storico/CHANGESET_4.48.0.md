# MTG Deck Studio 4.48.0 — changeset

Base: 4.47.0 (24cf2566110dbd1c4dd1a79a4cdad6a00abe6950).

## Funzionalità

- Editor: Ctrl/Cmd+click e modalità touch nelle quattro viste condivise, evidenziazione della selezione, spostamento multiplo atomico con Undo/Redo, permanenza sulla sezione sorgente, barra sticky.
- Zone personalizzate per mazzo, tab persistenti anche vuote, copia nella duplicazione, zone di pianificazione escluse dalla lista attiva. Nuova tabella additiva `deck_sections`, nessuna cancellazione di dati esistenti. Confronto "Tutte le zone" include anche le personalizzate.
- Bulk edit precompilato, sezioni tra parentesi quadre, verifica revisione e risoluzione di tutte le righe prima della sostituzione; unica transazione annullabile. Come l'import esistente consente liste incomplete/illegali da correggere.
- Taglia (X) carte per Commander/Brawl (100 secondo regola attuale); suggerimenti dal modello marginale locale (massimo 150 candidati, terre/MDFC-terre, comandanti e combo complete note protette); conferma sposta nel Maybeboard, evitando eliminazione definitiva.
- Gate condiviso `verify_release.py` e workflow GitHub Actions push/PR. Daemon: SHA pulito, staging Git archive, venv isolato, npm/test/build e Chromium, verifica locale prima di fermare la release attiva; backup pre-rilascio, health con versione/PID/asset e DB, rollback di codice/bundle/venv. Stato e log sotto dir dati. I file non committati non vengono eseguiti. Al primo avvio non esiste ancora una release verificata precedente; per caricare il nuovo supervisore riavviarlo manualmente. Il DB non viene ripristinato automaticamente. Il desktop nativo non acquisisce i nuovi controlli di editor.
- Guida: [GUIDA_ESECUZIONE.md](../GUIDA_ESECUZIONE.md) e [AUTO_RESTART.txt](../AUTO_RESTART.txt).

## Verifiche eseguite

- `verify_release.py` completato con esito positivo: npm ci, npm test (40 componenti standalone, 10 controlli probabilità, 8 controlli tag), TypeScript, build.
- 271 test Python (compresi transazioni, permessi, revisione, zone persistenti, tagli, rollback mock, rifiuto candidata senza marker, health HTTP reale con versione/PID).
- Chromium reale: test Router precedente e nuovo test editor; Ctrl+click nelle quattro viste, spostamento singolo/multiplo senza salto di zona, sezione personalizzata dopo reload, bulk edit, tagli e sticky mobile.
- Dati sintetici/SQLite temporaneo; non eseguito sul PC Windows dell'utente né verificato l'esito di GitHub Actions in remoto in questa fase. Nessuna configurazione personale o dato reale modificato.

## File toccati (54)

A = aggiunto, M = modificato. Nessun file rimosso; i bundle storici restano nel repository.

| Stato | Percorso |
|---|---|
| A | `.github/workflows/verify.yml` |
| M | `auto_restart.py` |
| M | `AUTO_RESTART.txt` |
| M | `AvviaWeb.bat` |
| M | `ConfiguraAggiornamentiAutomatici.bat` |
| M | `core/catalog.py` |
| A | `core/deck_sections.py` |
| M | `core/version.py` |
| M | `desktop/compare_ui.py` |
| M | `frontend/ARCHITECTURE.md` |
| A | `frontend/CHANGESET_4.48.0.md` |
| M | `frontend/package-lock.json` |
| M | `frontend/package.json` |
| M | `frontend/src/app/core/config/version.ts` |
| A | `frontend/src/app/features/decks/bulk-edit/bulk-edit.component.html` |
| A | `frontend/src/app/features/decks/bulk-edit/bulk-edit.component.ts` |
| A | `frontend/src/app/features/decks/deck-cuts/deck-cuts.component.html` |
| A | `frontend/src/app/features/decks/deck-cuts/deck-cuts.component.ts` |
| M | `frontend/src/app/features/decks/editor/editor.component.html` |
| M | `frontend/src/app/features/decks/editor/editor.component.ts` |
| M | `frontend/src/app/shared/components/card-list/card-list.component.html` |
| M | `frontend/src/app/shared/components/card-list/card-list.component.ts` |
| M | `frontend/src/app/shared/components/deck-compare/deck-compare.component.ts` |
| M | `frontend/src/styles/02-layout-and-editor.css` |
| M | `GUIDA_ESECUZIONE.md` |
| A | `release_manager.py` |
| M | `services/deck_compare.py` |
| A | `services/deck_cuts.py` |
| M | `shared/deck_stats.py` |
| M | `tests/test_auto_restart.py` |
| A | `tests/test_editor_features_browser.py` |
| A | `tests/test_editor_features.py` |
| A | `verify_release.py` |
| A | `web_dist/chunk-3A2GJ53I.js` |
| A | `web_dist/chunk-3ARUWBCK.js` |
| A | `web_dist/chunk-6WFWCLX3.js` |
| A | `web_dist/chunk-7BCZV5BX.js` |
| A | `web_dist/chunk-DBPJFUVI.js` |
| A | `web_dist/chunk-FZ7DKXAR.js` |
| A | `web_dist/chunk-GBIX6M4G.js` |
| A | `web_dist/chunk-JFGBEE7E.js` |
| A | `web_dist/chunk-JWPMUJAE.js` |
| A | `web_dist/chunk-RSZ6AEH6.js` |
| A | `web_dist/chunk-RWHRCZ3K.js` |
| A | `web_dist/chunk-SXESS5UA.js` |
| A | `web_dist/chunk-UYQSZRZV.js` |
| A | `web_dist/chunk-VIVNMJKJ.js` |
| A | `web_dist/chunk-VVCSF6WV.js` |
| A | `web_dist/chunk-XPLMVXBT.js` |
| M | `web_dist/index.html` |
| A | `web_dist/main-T72I37BV.js` |
| A | `web_dist/styles-75ZV7IZZ.css` |
| M | `webapp/server.py` |
| M | `windows/server.ps1` |
