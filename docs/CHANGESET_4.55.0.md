# Release 4.55.0 — Life Counter offline

Prima aprire l'app via HTTPS e attendere **Life Counter pronto offline** nelle opzioni. Si può scegliere **Apri offline** anche con rete attiva. In assenza di server l'avvio PWA apre il Life Counter locale automaticamente, purché lo snapshot sia pronto. La partita è condivisa fra online e offline nello stesso browser/origin, non sincronizzata fra dispositivi. Punti vita, impostazioni, Partner, danni, immagini locali e log Undo limitato persistono alla chiusura. I dadi restano una visualizzazione temporanea. La cancellazione dei dati del sito o l'eventuale evizione dello storage da parte del browser può rimuovere i dati. Ricerca del catalogo e selezione di mazzi remoti richiedono rete; comandanti manuali e immagini dal dispositivo sempre utilizzabili. Immagini del server vengono salvate offline solo se scaricabili, altrimenti il colore è il fallback.
 
La cache serve solo la modalità locale; il server online resta network-first e il daemon non cambia. Nessuna build committata.

## File aggiunti
- frontend/src/app/core/services/life-context.ts
- frontend/src/app/features/life-counter/offline/offline-life.component.ts
- frontend/src/app/features/life-counter/offline/offline-life.component.html
- frontend/tests/life-counter.cjs
- docs/CHANGESET_4.55.0.md

## File modificati
- core/version.py
- frontend/ARCHITECTURE.md
- frontend/package.json
- frontend/package-lock.json
- frontend/public/studio-worker.js
- frontend/src/main.ts
- frontend/src/app/core/config/version.ts
- frontend/src/app/core/services/pwa.service.ts
- frontend/src/app/core/services/life-counter.service.ts
- frontend/src/app/features/life-counter/life-counter.component.ts
- frontend/src/app/features/life-counter/life-counter.component.html
- frontend/src/app/features/life-counter/life-counter.component.css
- frontend/tests/pwa.cjs
- tests/test_web_server.py
- tests/test_angular_router_browser.py
- webapp/server.py

Nessuna eliminazione.
