# Release 4.66.0 — Etichette terre e navigazione

- Web 4.66.0; Android resta 4.62.0.
- Le terre che producono mana non ricevono automaticamente «Entra TAPpata»; «Abilità TAP» viene mantenuta solo per le attivazioni TAP non di mana. Una terra senza produzione di mana conserva l'eventuale etichetta di ingresso tappato. Le altre etichette e gli override manuali restano invariati. Il riconoscimento usa il testo Oracle e i tipi di terra; per testi multifaccia ambigui conserva le etichette originali.
- Probabilità pescata è raggiungibile da Strumenti, con la stessa finestra di calcolo.
- Info resta nell'intestazione accanto al download Android (nel menu hamburger su mobile); rimossa la duplicazione nella navigazione. URL invariato.
- Nessuna modifica al daemon, agli input Android offline/nativi o alla pipeline. Il worker APK successivo usa il codice della release attiva; il supervisore già in memoria si aggiorna integralmente solo al riavvio del servizio. Non fermare una build APK in corso soltanto per aggiornare il supervisore.
- Nessuna build eseguita o committata.

## Modificati

- `core/card_tags.py`
- `core/version.py`
- `frontend/package.json`
- `frontend/package-lock.json`
- `frontend/src/app/core/config/version.ts`
- `frontend/src/app/features/decks/editor/editor.component.html`
- `frontend/src/app/layout/header/header.component.html`
- `frontend/src/app/layout/navigation/navigation.component.html`
- `tests/test_card_tags.py`
- `tests/test_editor_features_browser.py`
- `tests/test_angular_router_browser.py`

## Aggiunti

- `docs/CHANGESET_4.66.0.md`
