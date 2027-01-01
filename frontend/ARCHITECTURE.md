# MTG Deck Studio — architettura Angular

## Struttura

```text
frontend/
  angular.json                         # configurazione build Angular CLI
  package.json / package-lock.json      # dipendenze e comandi
  tsconfig.json                        # alias e compilatore TypeScript
  src/
    main.ts                            # bootstrapApplication(App, appConfig)
    styles.css                         # ordine di import dei CSS globali
    styles/                            # fogli per area (ordine invariato)
    app/
      app.component.ts / .html          # shell, outlet e tavolo persistente
      app.config.ts / app.routes.ts    # provider Router e route lazy
      core/
        config/                        # costanti e versione fallback
        models/                        # contratti dialoghi / menu / form
        routing/                       # URL, guard, history, reuse editor
        services/
          api.service.ts                # solo trasporto HTTP e ApiError
          studio.service.ts             # stato applicativo, sessione e navigazione
          visible-price.service.ts      # observer, debounce e refresh prezzi
      layout/
        header/
        navigation/
        status/
      features/
        auth/login/
        dashboard/
        decks/
          deck-browser/                 # ricerca, personali, amministrazione
          editor/
          analysis/
          statistics/
          draw-calculator/
          improve-deck/
        collection/
        research/
        typical/
        practice/
          practice-route/              # target della route /practice
          components/piece-counters/    # controllo segnalini riutilizzato
      shared/
        components/                    # carte, mana, tag, grafici, compare,
                                       # ownership, preview, menu e toast
        dialogs/                       # host, layout, ricerca, import, Moxfield
        directives/                    # studioContext, studioPrice
        utils/                         # funzioni pure, calcoli e filtri
  tests/                                # test Node di architettura e utilita
web_dist/                               # solo nella release isolata, ignorato da Git
```

## Convenzioni

Angular 20, componenti standalone: non sono necessari NgModule aggregatori. Ogni
componente ha un file `*.component.ts` e un template `*.component.html`. I
componenti importano solo quello che utilizzano, tramite gli alias:
`@core/*`, `@shared/*`, `@features/*`, `@layout/*`.
Usare `core` per lo stato/configurazione/trasporto, `shared` per UI indipendente
da una feature e funzioni pure, `features` per una sezione. Core e shared non
devono dipendere da feature o layout. Le funzioni pure sono condivise tra i livelli.

Non si creano componenti duplicati per liste, dettagli carte, mana, immagini,
grafici o dialoghi; usare i componenti condivisi con gli Input/Output disponibili.
Il browser dei mazzi e un solo componente parametrizzato per le tre modalita.
I controlli segnalini del tavolo sono condivisi fra campo di battaglia e altre zone.
I componenti practice e editor rimangono coordinatori delle loro funzioni complesse;
le logiche di partita e le chiamate agli endpoint restano inalterate.

## Compatibilita

Dalla 4.47.0 gli URL delle sezioni sono gestiti da Angular Router con lazy loading,
guard per sessione e diritti, route data per riutilizzare il browser mazzi e ID
nell'URL dell'editor. Il server Flask serve index.html solo per le route SPA
riconosciute: API inesistenti e asset mancanti continuano a restituire 404.
Il tavolo rimane montato nella shell, fuori dal router-outlet, ed e nascosto
quando si cambia sezione. La cronologia usa quella del browser; logout/cambio
account azzera il tavolo. Il refresh completo del browser non conserva la partita
in RAM: usare il salvataggio partita esistente.
Database, formati import/export e API di gioco non sono migrati.
La logica della sessione (incluso 401) rimane nella facade Studio, separata dal
nuovo ApiService. Il monitor prezzi e separato in VisiblePriceService.

I fogli globali sono suddivisi per area ma mantengono lo stesso ordine della
cascata CSS originale per non cambiare layout desktop/mobile. Il CSS compilato
di questa release ha lo stesso nome hash del precedente. Non convertire
automaticamente CSS globali in CSS incapsulati senza verificare le dipendenze
tra le sezioni, in particolare overlay, griglie e tavolo di prova.

## Sviluppo e verifica

```bash
cd frontend
npm ci
npm test
npm run typecheck
npm start
```

`npm start` usa il proxy Angular CLI configurato per il backend locale.
In produzione il server Flask serve `web_dist/index.html` e i relativi asset.
Per evitare incoerenze, aggiornare nello stesso commit il sorgente e il bundle
prodotto da `gestione/verify_release.py` soltanto nella release isolata. `web_dist/` non è tracciato da Git. Non modificare direttamente i file minificati.
I bundle storici gia presenti nel repository non sono stati eliminati.
Essi non sono utilizzati da index.html della versione corrente.

## Audit

Per il dettaglio della riorganizzazione, vedi [CHANGESET_4.46.0.md](CHANGESET_4.46.0.md).
Per routing, test e file toccati vedi [CHANGESET_4.47.0.md](CHANGESET_4.47.0.md).
Per avvio e parametri vedi [GUIDA_ESECUZIONE.md](../GUIDA_ESECUZIONE.md).
Ogni modifica futura deve riportare i percorsi dei file toccati, il risultato dei
test eseguiti e il relativo commit.

## Editor 4.48.1

- Editor coordina la selezione multipla solo con Ctrl+click e la barra sticky delle zone;
  CardList rimane riutilizzabile, con opt-in multiSelect e output multiPick.
  Gli spostamenti multipli sono nel menu contestuale; nessuna toolbar dedicata.
- DeckCuts è visibile sopra 100 carte; a 100 un Commander usa ImproveDeck.
- Bulk edit e deck-cuts sono componenti standalone della feature decks.
- Le zone aggiuntive sono restituite da API deck.zones (anche se vuote).
- Gli spostamenti multipli e il bulk edit sono transazioni con revisione
  ottimistica e Undo/Redo. I tagli sono spostamenti nel Maybeboard.
- La pipeline verify_release.py ricompila e prova i sorgenti di ogni commit
  prima del rilascio. Vedi CHANGESET_4.48.0.md, CHANGESET_4.48.1.md e GUIDA_ESECUZIONE.md.

## Stato attività e Life counter (4.49.0)

- ActivityService registra le richieste API attive, anche quelle silenziose;
  Studio interroga /api/activity ogni 4 secondi per i lavori server, filtrati
  per accesso ai mazzi e account. Le richieste del monitor non contano.
- Status conserva l'altezza della banda tra Pronto e Caricamento in corso.
  Le indicazioni del power provvisorio distinguono attesa e intervento manuale.
- LifeCounter è una feature standalone lazy-loaded (/life-counter); il servizio
  LifeCounterService mantiene 2–6 giocatori, punti vita, nomi e undo in memoria,
  e persiste la partita nel localStorage del browser (non nel database).

## Life counter 4.50.0

- L'ingresso nella route Life counter attiva la modalità schermo intero dell'app.
- Le zone laterali invisibili usano Pointer Events per tap (±1), pressione
  >=500 ms (±10) e swipe >=40 px (danni Commander), senza doppio incremento.
- LifeCounterService migra la partita locale precedente e registra il danno
  ricevuto per posizione dell'avversario e nome del comandante (Partner separati).
  Danno e PV sono aggiornati insieme e annullabili con una singola operazione.
- Le opzioni centrali selezionano giocatori, mazzi personali via /api/decks,
  colori e carte via /api/search. Nessuna modifica alle API o al database.
- Dadi D6/D20 animati, con spareggio fra i soli giocatori a pari merito.

## Life counter 4.51.0

- Danno Commander: sorgenti per proprietario e nome della carta, incluso il
  comandante del giocatore che riceve il danno. Il controllore non modifica
  l'identità della sorgente.
- Comandanti manuali: uno o due nomi salvati localmente per ciascun giocatore,
  indipendentemente da login e mazzi salvati. L'assegnazione manuale scollega
  l'eventuale mazzo selezionato senza cambiare carte o database.
- Danni generici preesistenti, quando vengono specificati i comandanti, restano
  non attribuiti e non determinano l'eliminazione; si possono attribuire ai
  singoli comandanti senza sottrarre nuovamente punti vita.

## Responsive 4.53.0

- `styles/11-responsive-windows.css` centralizza il layout viewport-safe della shell e delle finestre interattive: intestazione a più righe sui dispositivi stretti, azioni interamente raggiungibili, modali centrate con safe-area e contenuto scrollabile.
- `window-close` è il target condiviso della X di chiusura (modali, menu contestuali, identità colore, dettagli espansi, Life Counter). Il pulsante rimane fuori dal corpo scrollabile o in una testata sticky.
- Le tabelle, i tab e il tavolo conservano lo scroll interno. I test Chromium Router ed Editor verificano larghezze 320–768 px, orientamento orizzontale, chiusura e geometria delle finestre; la build è esclusiva del gate del daemon.

## PWA 4.54.0

- Angular copia `public/` nella release isolata: manifest, icone e worker sono sorgenti, non bundle.
- PwaService registra il worker in contesti sicuri e gestisce il prompt di installazione; il dialogo condiviso offre istruzioni se il browser non espone il prompt.
- Worker intenzionalmente senza Cache Storage: solo navigazioni GET dello stesso origin, sempre dalla rete; API, health, richieste mutanti e asset passano direttamente al browser. In assenza rete mostra una pagina anonima di errore, non dati salvati. Anche un rollback a una versione priva del worker continua a funzionare.
- Il server restituisce no-store su tutti gli entry point SPA, manifest e worker (anche se il file non esiste); gli asset fingerprinted mantengono la normale cache HTTP.
- Il controllo /api/health a pagina visibile ogni 60 secondi e al ritorno in primo piano segnala una versione diversa da quella compilata (anche rollback); nessun reload automatico. Il reload esplicito avverte di salvare il lavoro. Il daemon resta l'unico responsabile di build, verifica, attivazione e rollback.
- Installazione su Android tramite URL HTTPS Tailscale Serve; anche fuori rete serve una connessione al server. Nessun supporto offline ai dati in questa release.

## Life Counter offline 4.55.0

- `/offline-life` usa lo stesso componente standalone e lo stesso servizio partita, ma il bootstrap locale non attiva router, sessione, API, polling, catalogo o frontend autenticato.
- PwaService prepara in background una copia dei soli sorgenti compilati pubblici: il manifest HTTP elenca gli asset fingerprinted della release e identifica lo shell tramite hash; il worker rende visibile il nuovo snapshot solo dopo aver verificato e scaricato tutti i file. Il precedente snapshot completo resta disponibile se la preparazione fallisce. Si conservano al massimo due snapshot completi.
- La cache è utilizzabile solo dal percorso locale. Le navigazioni online continuano a usare no-store e le API non vengono intercettate. Se root/dashboard/login/life-counter non sono raggiungibili, il worker apre lo shell locale se preparato. Un rollback online non viene sostituito dalla cache; lo shell locale resta l'ultima copia completa.
- Partita persistita nel localStorage dello stesso origin (chiave storica), con log Undo limitato e associato allo stato corrente. I colori precedentemente predefiniti migrano alla nuova palette; gli altri colori restano invariati. Immagini selezionate esplicitamente, se scaricabili, compresse e salvate nella partita, oppure si può importare un'immagine locale anche offline. Impostazioni e danni dei Partner restano indipendenti. Nessuna cache di sessioni o dati API; ricerca carte e scelta dei mazzi dal server restano online.

## Mobile 4.56.0

- Il servizio LifeDeviceService è limitato alla durata del componente Life Counter, condiviso anche con lo shell offline. Preferenze locali separate dalla partita; Wake Lock attivo solo in primo piano e rilasciato all'uscita, con ripristino al ritorno e fallback esplicito. Vibrazione facoltativa e schermo intero nativo su richiesta, se consentiti dal browser.
- La mano usa la larghezza del proprio container e il numero di carte per calcolare l'avanzamento progressivo. Il bordo esposto resta interattivo; Sfoglia mano offre la navigazione a dimensione piena anche con molte carte. I dettagli usano gli UID della zona o della lista visibile, senza esporre zone private avversarie.

## Android 4.57.0 e menu responsive

- Il bootstrap verifica la piattaforma Capacitor Android e carica soltanto AndroidHome, senza avviare Studio/PwaService. Il Life Counter usa lo stesso componente, servizio di persistenza e contesto locale. NativeStudio è un adapter per apertura sicura del server, feedback e schermo acceso; il comportamento web/PWA resta invariato.
- `mobile/android/` è uno spazio npm distinto. Il progetto Capacitor nativo si genera su richiesta da asset della release verificata del daemon: CLI/SDK/Gradle non partecipano alla verifica web. Un'Activity WebView separata senza bridge carica l'app online in HTTPS; le sessioni e i dati locali sono separati per origine.
- Sotto 900 px Header usa un dialog nativo laterale, con le stesse azioni Angular del desktop (un solo template). Focus, Escape e backdrop sono gestiti con il dialog; la X chiude esplicitamente. Il test Chromium Router copre l'apertura/chiusura e l'accesso all'account.

## Distribuzione Android 4.58.0

- L'adapter NativeStudio controlla la release via HTTPS nativo, con timeout, limite dimensione metadati, redirect disabilitati, confronto versionCode e certificato locale; apre il download nel browser soltanto su richiesta. Nessuna intercettazione delle API del server remoto.
- Il menu condiviso desktop/mobile apre la sezione APK usando soltanto i metadati pubblici senza cache. Il daemon genera l'APK come subprocess opzionale dopo health e rollback web; firma e pubblicazione atomica avvengono fuori dal checkout. Le release Android non sono un requisito di salute della web app.

## Info e segnalazioni

La feature standalone `features/info/` è raggiungibile da `/info` e dal menu. Il servizio API esistente invia al backend solo i campi del form e un eventuale screenshot; le credenziali SMTP e il destinatario non fanno parte del bundle. La pagina è online, non viene inserita nella cache offline del Life Counter.
