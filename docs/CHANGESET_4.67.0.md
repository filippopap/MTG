# Release 4.67.0 — Ricerca rapida e analisi matematica

- Web 4.67.0; Android 4.62.0 invariata.
- Opzioni di visualizzazione: indicazioni delle viste in cui ogni colonna opzionale è mostrata; badge automatici quantità/Game Changer invariati.
- Editor: fino a otto risultati rapidi dopo 350 ms di inattività (catalogo locale per autenticati; gli ospiti seguono la ricerca online già prevista). Nessuna apertura automatica della finestra: Cerca, Invio e ricerca avanzata aprono la ricerca completa. Il nome apre i dettagli e il + aggiunge una copia nel Main.
- Ricerca aggiunta: mantenute le carte già presenti fra i risultati compatibili con i filtri di formato/colore e collezione, senza allentare la validazione all'inserimento. Quantità live per tutte le sezioni, + persistente in griglia e disponibile anche nelle viste elenco. Il selettore specifico del comandante conserva il proprio flusso.
- I Miei Mazzi: colonne, slot colori e azioni allineati; disposizione adattiva su schermi piccoli e mantenimento delle informazioni disponibili.
- Statistiche singolo mazzo: Main effettivo, carte MDFC con retro terra separate, probabilità ipergeometriche di terre (mano iniziale, almeno 3 in 9 carte, almeno 4 in 10), media attesa, mediana e deviazione standard MV, percentuale MV <=2, fonti terrestri per colore e probabilità di almeno una fonte/ruolo (ramp, pescata, interazione). I dati sono separati dalla vista filtrata per zona. Fonti da produced_mana e sottotipi base, non sono probabilità di lancio reale; non includono acceleratori, tutor o mulligan.
- Statistiche aggregate: medie non ponderate per mazzo, denominatori espliciti, carte non base più ricorrenti per presenza in Main + Commander; esclusioni e filtri esistenti rispettati. Nessun servizio esterno necessario per i calcoli.
- Riferimenti funzionali: Deckstats (mana curve, land/ramp e probabilità), DeckFlow (fonti di mana). Implementazione originale.
- Nessun cambiamento ai processi di deployment, nessuna build o APK aggiunti. Test browser esclusivamente nella pipeline isolata del daemon.

## Modificati
- `core/catalog.py`
- `core/version.py`
- `shared/deck_stats.py`
- `webapp/server.py`
- `frontend/package.json`
- `frontend/package-lock.json`
- `frontend/src/app/core/config/version.ts`
- `frontend/src/app/shared/components/add-card-search/add-card-search.component.ts`
- `frontend/src/app/shared/components/add-card-search/add-card-search.component.html`
- `frontend/src/app/shared/components/card-list/card-list.component.ts`
- `frontend/src/app/shared/components/card-list/card-list.component.html`
- `frontend/src/app/shared/dialogs/search/search-dialog.component.ts`
- `frontend/src/app/shared/dialogs/search/search-dialog.component.html`
- `frontend/src/app/shared/dialogs/layout/layout-dialog.component.ts`
- `frontend/src/app/shared/dialogs/layout/layout-dialog.component.html`
- `frontend/src/app/features/decks/deck-browser/deck-browser.component.html`
- `frontend/src/app/features/decks/statistics/statistics.component.html`
- `frontend/src/styles/02-layout-and-editor.css`
- `frontend/src/styles/04-card-list.css`
- `frontend/src/styles/06-dashboard-and-browser.css`
- `tests/test_web_server.py`
- `tests/test_editor_features_browser.py`

## Aggiunti
- `core/deck_math.py`
- `tests/test_deck_math.py`
- `docs/CHANGESET_4.67.0.md`
