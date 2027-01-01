# Release 4.54.0 — Progressive Web App

Installazione da browser, icone Android e modalità standalone. Worker senza cache persistente per non interferire con daemon, rollback e sessioni. Verifica periodica della versione server, ricarica solo esplicita; pagina di errore offline senza dati personali. Non è un APK nativo e i moduli richiedono ancora la connessione al backend.

## Installazione
Aprire l'indirizzo HTTPS di Tailscale Serve (senza esporre pubblicamente il server), scegliere **Installa applicazione** oppure la voce di installazione/Aggiungi alla schermata Home nel menu del browser. Da Android aprire l'icona MTG Studio. Tailscale e il server devono essere attivi. HTTP via indirizzo LAN non consente l'installazione PWA standard; localhost è un'eccezione di sviluppo.

## File aggiunti (6)
- frontend/public/manifest.webmanifest
- frontend/public/icons/icon-192.png
- frontend/public/icons/icon-512.png
- frontend/public/studio-worker.js
- frontend/src/app/core/services/pwa.service.ts
- frontend/tests/pwa.cjs

## File modificati (13)
- core/version.py
- frontend/ARCHITECTURE.md
- frontend/angular.json
- frontend/package.json
- frontend/package-lock.json
- frontend/src/index.html
- frontend/src/app/app.component.ts
- frontend/src/app/core/config/version.ts
- frontend/src/app/layout/header/header.component.ts
- frontend/src/app/layout/header/header.component.html
- webapp/server.py
- tests/test_web_server.py
- tests/test_angular_router_browser.py

## File aggiunto di documentazione
- docs/CHANGESET_4.54.0.md

Nessuna eliminazione. Nessuna modifica al daemon, database o configurazione personale. Nessuna build nel checkout. Test frontend, typecheck e Python source-only prima di pubblicare; test browser e build nel normale gate isolato del supervisore.
