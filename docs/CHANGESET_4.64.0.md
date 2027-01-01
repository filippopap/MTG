# Release 4.64.0 — Editor, ricerca e statistiche personali

- Web 4.64.0; Android resta 4.62.0.
- Dettagli carta desktop ingranditi, metriche responsive e punteggi non disponibili nascosti.
- Bulk edit in Importa/esporta, Statistiche locali e finestra Strumenti (EDHREC, modifiche, analisi, migliora, combo, Compara).
- Filtri/ordinamento personali salvati per account. Filtri avanzati dei mazzi, selezione individuale o per gruppi per le statistiche aggregate.
- Ricerca avanzata carte condivisa fra editor e ricerca carta, con query Scryfall e ordinamento; catalogo locale per le funzioni compatibili.
- Nessuna build committata, entry point e pipeline del daemon invariati.

## Modificati

- `core/catalog.py`
- `core/local_query.py`
- `core/version.py`
- `frontend/package-lock.json`
- `frontend/package.json`
- `frontend/src/app/core/config/version.ts`
- `frontend/src/app/features/decks/analysis/deck-analysis.component.html`
- `frontend/src/app/features/decks/deck-browser/deck-browser.component.html`
- `frontend/src/app/features/decks/deck-browser/deck-browser.component.ts`
- `frontend/src/app/features/decks/editor/editor.component.html`
- `frontend/src/app/features/decks/editor/editor.component.ts`
- `frontend/src/app/features/decks/statistics/statistics.component.html`
- `frontend/src/app/features/decks/statistics/statistics.component.ts`
- `frontend/src/app/features/practice/practice.component.html`
- `frontend/src/app/features/practice/practice.component.ts`
- `frontend/src/app/features/research/research.component.html`
- `frontend/src/app/features/research/research.component.ts`
- `frontend/src/app/features/typical/typical.component.html`
- `frontend/src/app/shared/components/deck-compare/deck-compare.component.html`
- `frontend/src/app/shared/dialogs/search/search-dialog.component.html`
- `frontend/src/app/shared/dialogs/search/search-dialog.component.ts`
- `frontend/src/styles/02-layout-and-editor.css`
- `frontend/src/styles/06-dashboard-and-browser.css`
- `frontend/src/styles/10-detail-panels.css`
- `services/card_research.py`
- `tests/test_angular_browser.py`
- `tests/test_editor_features_browser.py`
- `tests/test_web_server.py`
- `webapp/server.py`

## Aggiunti

- `docs/CHANGESET_4.64.0.md`
- `frontend/src/app/shared/components/advanced-card-search/advanced-card-search.component.html`
- `frontend/src/app/shared/components/advanced-card-search/advanced-card-search.component.ts`
- `frontend/src/app/shared/utils/card-search-query.ts`
- `frontend/tests/card-search.cjs`
- `webapp/deck_filters.py`
