# Release 4.65.0 — Collezione, Strumenti, compatibilità APK

- Web 4.65.0; Android resta 4.62.0.
- Componente standalone condiviso per aggiungere carte con query libera o ricerca avanzata; riusato nell'Editor e nella Collezione. Il filtro avanzato della Collezione cerca nelle carte possedute (ospite: catalogo online) e rispetta ordinamento/paginazione.
- Strumenti è un menu espandibile; ogni voce apre una finestra esclusiva, EDHREC ha due tab. Combo presenti rimane raggiungibile da Suggerisci combo o dalla metrica.
- Il worker APK confronta versione Android e impronta dei sorgenti offline/nativi con la release attiva verificata (non il solo SHA web). Continua su release equivalenti, annulla su cambi incompatibili o disabilitazione. Firma, controllo versione, pubblicazione atomica e SHA reale di provenienza invariati. Il retry non riparte solo per un cambio web compatibile.
- La CI controlla gli input Android tra base e head e richiede un incremento di versione se cambiano. Inventario esplicito in core/android_inputs.py; include codice nativo, Life Counter/AndroidHome, dipendenze condivise, asset e configurazione. Il solo numero di versione web è ignorato. Aggiornare l'inventario se si introducono nuove dipendenze offline.
- Un worker APK già avviato con codice 4.64 o precedente applica ancora la vecchia regola fino a quando termina. Il processo successivo usa la nuova logica; il supervisore già in memoria può conservare il retry precedente fino a un riavvio naturale/manuale.
- Nessuna build eseguita o committata, entry point e gate del daemon invariati.

## Modificati

- `.github/workflows/verify.yml`
- `core/version.py`
- `frontend/package-lock.json`
- `frontend/package.json`
- `frontend/src/app/core/config/version.ts`
- `frontend/src/app/features/collection/collection.component.html`
- `frontend/src/app/features/collection/collection.component.ts`
- `frontend/src/app/features/decks/analysis/deck-analysis.component.html`
- `frontend/src/app/features/decks/analysis/deck-analysis.component.ts`
- `frontend/src/app/features/decks/editor/editor.component.html`
- `frontend/src/app/features/decks/editor/editor.component.ts`
- `frontend/src/app/features/decks/statistics/statistics.component.html`
- `frontend/src/app/features/decks/statistics/statistics.component.ts`
- `frontend/src/styles/02-layout-and-editor.css`
- `gestione/android_release.py`
- `tests/test_android_release.py`
- `tests/test_angular_browser.py`
- `tests/test_editor_features_browser.py`
- `tests/test_web_server.py`
- `webapp/server.py`

## Aggiunti

- `core/android_inputs.py`
- `docs/CHANGESET_4.65.0.md`
- `frontend/src/app/shared/components/add-card-search/add-card-search.component.html`
- `frontend/src/app/shared/components/add-card-search/add-card-search.component.ts`
- `gestione/check_android_version.py`
- `tests/test_android_inputs.py`
