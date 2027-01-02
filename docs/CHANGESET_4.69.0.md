# Release 4.69.0 — Simulazione del mana effettivo

- Web 4.69.0; Android 4.62.0 invariata.
- Nuova sezione Statistiche → Affidabilità del mana effettivo. Calcolo su richiesta in background (1.000 mescolamenti deterministici, turni 1–12, opzione prima pescata), senza modificare il calcolo ipergeometrico esatto della 4.68.
- Una traiettoria gioca una terra per turno e investe in risorse di mana riconosciute con una strategia greedy deterministica, senza leggere le future pescate. I costi virtuali delle magie sono verificati senza lanciarle; la probabilità non include la presenza della magia in mano. Il matching dei simboli è con fonti distinte.
- Fetch gratuite TAP/sacrificio (anche costo vita), con tipi/base richiesti e bersagli realmente rimasti nel grimorio, ingresso TAP/STAP; Fabled Passage con condizione di quattro terre. Non simula catene di fetch, ricerche con costi complessi o tutte le condizioni di entrata.
- MDFC terra/magia scelte una sola volta dalla mano, MDFC terra/terra con scelta del lato; le trasformabili non sono terre giocabili dalla mano. Salvataggio dei testi Oracle delle facce nei nuovi dati catalogo; fallback prudenziale per dati precedenti.
- Fonti riconosciute: mana rock/dork a costo fisso, produzione multipla incondizionata, Arcane Signet/Command Tower limitati all'identità del Commander, Signet con input di mana pagato realmente, fonti con utilizzo singolo (Mana Vault senza riattivazione, Lotus Petal), rituali semplici, ricerca terre incondizionata (anche Cultivate con 1 terra in mano e 1 sul campo), Treasure immediati e riduttori semplici per tipo/colore che non riducono i simboli colorati. Le creature senza fretta non tapperanno nel turno di entrata (il modello tratta conservativamente anche la fretta come ritardo).
- Shockland con pagamento vita assunto, fastland, slowland, checkland e comuni fonti con danno a sé stessi. Altre condizioni vengono trattate conservativamente o non simulate: nessun totale vita, mana condizionale complesso, sequenze ottimali, avversari, mulligan, pescata aggiuntiva, tasse Commander, costi addizionali o effetti non riconosciuti.
- Nuova metrica 0–100: media ponderata per copie valutate in curva. Baseline simulata con sole terre reali (fetch e MDFC terra/terra incluse) usando gli stessi mescolamenti; differenza in punti percentuali con acceleratori/MDFC terra-magia. IC Wilson 95% per costi individuali; solo errore campionario. Mana screw e color screw in curva o entro un turno; proxy flood = almeno due terre non MDFC rimaste in mano dopo il turno. Commander separati, media del primo turno pagabile condizionata al successo entro T12.
- Controlli di riferimento: esempi 99 carte/36 terre WU della 4.68: esatto 76,69% / 57,97%; simulazioni 76,2% / 57,3%, entrambi negli intervalli Wilson. L'algoritmo simulato non sostituisce il calcolo esatto.
- Power locale v4.4: copertura colori marginale include fetch con bersagli compatibili, limitate dal numero di bersagli e peso 0,8; MDFC terra/magia 0,65 (stesso peso del conteggio terre strutturale), lato di terra alternativo 0,65 per colori non già presenti sul fronte. Disponibilità esatta in curva e altri pesi invariati; non si usa Monte Carlo direttamente nel Power per evitare calcoli costosi e incertezza campionaria nelle ricerche di miglioramento.
- Endpoint GET /api/decks/{did}/mana-simulation, autorizzazioni identiche a statistiche. Cache RAM LRU 16 risultati con chiave da composizione e soli dati di gioco, opzione di prima pescata. Un calcolo concorrente, massimo 250 carte, limite 30s, attività con conteggio simulazioni completate; gli errori non sono memorizzati. Nessuna chiamata a servizi esterni.
- Nessun cambiamento a daemon, workflow, Android e Life Counter; nessun artefatto compilato, nessuna migrazione distruttiva.

## Modificati
- `core/catalog.py`
- `core/version.py`
- `services/deck_power.py`
- `services/power_model.py`
- `webapp/server.py`
- `frontend/package.json`
- `frontend/package-lock.json`
- `frontend/src/app/core/config/version.ts`
- `frontend/src/app/core/services/activity.service.ts`
- `frontend/src/app/features/decks/analysis/deck-analysis.component.html`
- `frontend/src/app/features/decks/deck-browser/deck-browser.component.html`
- `frontend/src/app/features/decks/editor/editor.component.html`
- `frontend/src/app/features/decks/statistics/statistics.component.ts`
- `frontend/src/app/features/decks/statistics/statistics.component.html`
- `tests/test_web_server.py`
- `tests/test_angular_browser.py`

## Aggiunti
- `core/mana_simulation.py`
- `frontend/src/app/features/decks/statistics/mana-simulation.component.ts`
- `frontend/src/app/features/decks/statistics/mana-simulation.component.html`
- `tests/test_mana_simulation.py`
- `docs/CHANGESET_4.69.0.md`
