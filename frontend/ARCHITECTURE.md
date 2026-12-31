# MTG Deck Studio — architettura Angular

## Struttura

```text
frontend/
  angular.json                         # configurazione build Angular CLI
  package.json / package-lock.json      # dipendenze e comandi
  tsconfig.json                        # alias e compilatore TypeScript
  src/
    main.ts                            # bootstrapApplication(App)
    styles.css                         # ordine di import dei CSS globali
    styles/                            # fogli per area (ordine invariato)
    app/
      app.component.ts / .html          # shell e composizione delle pagine
      core/
        config/                        # costanti e versione fallback
        models/                        # contratti dialoghi / menu / form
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
          components/piece-counters/    # controllo segnalini riutilizzato
      shared/
        components/                    # carte, mana, tag, grafici, compare,
                                       # ownership, preview, menu e toast
        dialogs/                       # host, layout, ricerca, import, Moxfield
        directives/                    # studioContext, studioPrice
        utils/                         # funzioni pure, calcoli e filtri
  tests/                                # test Node di architettura e utilita
web_dist/                               # bundle Angular servito da Flask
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

Questa release non cambia gli URL pubblici: mantiene la navigazione a signal con
cronologia interna, necessaria anche a conservare il tavolo di prova montato al
cambio pagina. Non introduce Angular Router, ne nuove dipendenze runtime.
Il server Flask continua a servire SPA e API dagli stessi endpoint. Il database,
autenticazione, impostazioni, formati import/export non sono migrati.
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
npm run build
npm start
```

`npm start` usa il proxy Angular CLI configurato per il backend locale.
In produzione il server Flask serve `web_dist/index.html` e i relativi asset.
Per evitare incoerenze, aggiornare nello stesso commit il sorgente e il bundle
prodotto da `npm run build`. Non modificare direttamente i file minificati.
I bundle storici gia presenti nel repository non sono stati eliminati.
Essi non sono utilizzati da index.html della versione corrente.

## Audit

Per il dettaglio della riorganizzazione, vedi [CHANGESET_4.46.0.md](CHANGESET_4.46.0.md).
Ogni modifica futura deve riportare i percorsi dei file toccati, il risultato dei
test eseguiti e il relativo commit.
