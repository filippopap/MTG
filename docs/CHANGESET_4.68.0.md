# Release 4.68.0 — Affidabilità del mana e profilo

- Web 4.68.0; Android 4.62.0 invariata.
- Probabilità ipergeometrica multivariata di pagare i costi fissi con fonti terrestri distinte. Scelta del turno (1–12), pescata al primo turno e filtro conservativo delle terre con testo di ingresso TAP. Una terra = un mana, fonti dichiarate assunte utilizzabili. Nessun ramp, mulligan, fetch, sconto, tassa, condizione di produzione o sequencing. Costi X, neve, Phyrexian, ibridi a due mana, oltre 12 mana/8 simboli specifici o limite degli stati non valutati; ibridi a un mana supportati.
- Verificati gli esempi WU su 9 carte di 99: 76,69% e 57,97%.
- Affidabilità mana 0–100: media in curva pesata per copie valutabili del Main, copertura esplicita, Commander separati (minimo individuale); non è probabilità di vittoria né di pescare e lanciare la magia. Visibile per mazzo e nelle medie dei mazzi selezionati.
- Power locale v4.3: disponibilità del mana con fonti distinte per costi supportati e metadati sufficienti; fallback precedente per casi non valutabili. Consistenza iniziale: aggiunto indicatore costi economici al turno 2, con copertura minima; MDFC separate dalle terre effettive.
- Login: nome utente vuoto; opzione esplicita di accesso per 30 giorni tramite cookie HttpOnly, SameSite Strict e Secure in modalità HTTPS. Token casuale salvato solo come hash in SQLite, revocato al logout e al cambio password (altre sessioni persistenti). Nessuna password nel browser storage. Stesso browser e origine, non login condiviso fra dispositivi.
- Profilo personale: nome, cognome, email facoltativa, ruolo, data creazione se conosciuta, numero di mazzi personali attualmente presenti (pubblici/privati), carte e copie in collezione; dialog separato per cambio password. Migration SQLite additiva.
- Nessun cambiamento a daemon, workflow, Android e Life Counter; nessun artefatto compilato.

## Modificati
- `core/catalog.py`
- `core/deck_math.py`
- `core/version.py`
- `services/power_model.py`
- `services/power_scores.py`
- `webapp/server.py`
- `frontend/package.json`
- `frontend/package-lock.json`
- `frontend/src/app/core/config/version.ts`
- `frontend/src/app/core/services/studio.service.ts`
- `frontend/src/app/features/auth/login/login.component.ts`
- `frontend/src/app/features/auth/login/login.component.html`
- `frontend/src/app/layout/header/header.component.ts`
- `frontend/src/app/layout/header/header.component.html`
- `frontend/src/app/features/decks/statistics/statistics.component.ts`
- `frontend/src/app/features/decks/statistics/statistics.component.html`
- `frontend/src/app/features/decks/editor/editor.component.html`
- `frontend/src/app/features/decks/deck-browser/deck-browser.component.html`
- `frontend/src/app/features/decks/analysis/deck-analysis.component.html`
- `tests/test_web_server.py`
- `tests/test_angular_browser.py`
- `tests/test_angular_router_browser.py`
- `tests/test_editor_features_browser.py`
- `tests/test_ghost_browser.py`
- `tests/check_combo_identity_browser.py`
- `tests/check_ownership_browser.py`
- `tests/check_swap_browser.py`

## Aggiunti
- `core/mana_probability.py`
- `frontend/src/app/features/auth/profile/profile.component.ts`
- `frontend/src/app/features/auth/profile/profile.component.html`
- `tests/test_mana_probability.py`
- `docs/CHANGESET_4.68.0.md`
