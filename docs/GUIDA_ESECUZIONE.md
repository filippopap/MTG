# Guida operativa MTG Deck Studio 4.52.0

Tutti i comandi sono relativi alla radice del repository, salvo diversa indicazione. Le build del frontend non sono presenti nel repository; vengono generate unicamente nella release isolata.

## Windows
- Requisiti: Git, Python 3.10+ con Tkinter, Node compatibile con Angular 20.3 (20.19+, 22.12+ o 24+), npm; Playwright e Chromium sono installati durante la verifica.
- Desktop: `gestione\Avvia.bat`.
- Scelta profilo: `gestione\AvviaStudio.bat`.
- LAN: `gestione\AvviaWeb.bat`. Lasciare aperta la console; Ctrl+C ferma il supervisore.
- Server privato: `gestione\InstallaServerWindows.bat` una tantum, poi `gestione\AvviaServerWindows.bat`. Non avviare anche il server LAN sulla stessa porta.
- Arresto: `gestione\ArrestaServerWindows.bat`.
- Stato: `gestione\StatoServerWindows.bat`.
- Profilo e porta: `gestione\CambiaProfiloServerWindows.bat`.
- Tailscale: `gestione\ConfiguraAccessoRemotoWindows.bat` (Serve privato, niente Funnel).
- Backup/manutenzione: `gestione\BackupServerWindows.bat`.
- Scorer opzionale: `gestione\InstallaEDHPower.bat` oppure `gestione\InstallaEDHPowerServerWindows.bat`.
- Disinstallazione del task (dati conservati): `gestione\DisinstallaServerWindows.bat`.

### Migrazione 4.51 -> 4.52
Non fermare il daemon e non fare pull manuale mentre sta verificando. Il vecchio daemon può esportare, verificare e avviare la nuova candidata tramite gli stessi entry point radice: verify_release.py, server_host.py, web_server.py e requirements*.txt. Il task pianificato continua a puntare a server_host.py nella radice, che delega alla stessa funzione nella cartella gestione. Il percorso della cache e dei dati non cambia. Dopo che la nuova release risulta attiva e sana, per caricare la nuova implementazione del supervisore nella memoria, eseguire un arresto e un avvio da gestione; non reinstallare il server. Se è necessario recuperare una mancata installazione, verificare git status e log prima di intervenire.

### Git e log
`gestione\ConfiguraAggiornamentiAutomatici.bat` (scelta 1 per abilitare origin/master; 2 per i soli commit locali). Il file marker e i log vengono lasciati nella cartella dati esistente.
```powershell
Test-Path "$env:LOCALAPPDATA\MTGDeckStudio\auto-update.enabled"
Get-Content "$env:LOCALAPPDATA\MTGDeckStudio\server-logs\auto-restart.log" -Tail 50 -Wait
git status --short
```
Il daemon controlla Git ogni 60 secondi, richiede master pulito e fast-forward, verifica una release isolata e aggiorna HEAD solo dopo health check. In caso di errore mantiene la release precedente. Vedi AUTO_RESTART.txt.

### CLI
Compatibilità: `python server_host.py --help`, `python auto_restart.py --help`, `python web_server.py --help`, `python server_admin.py --help`, `python studio_launcher.py --help`, `python spellbook_catalog.py --help`. Le implementazioni degli strumenti si trovano in gestione; è possibile anche usare python -m gestione.<modulo>. I dati restano nella directory MTG_DATA_DIR o nella cartella dati predefinita.

## Linux/Raspberry e Docker
Queste modalità di distribuzione non compilano Angular: utilizzano la cartella app di una release già verificata. Il supervisore può creare la release in un checkout Git su una macchina con Python, Node/npm e Chromium (`python -m gestione.auto_restart --mode lan`); verificare il marker verified.json e l'attivazione sana. Usare una copia fidata della cartella app e del marker verified.json della release per installare sui dispositivi di destinazione.

- Raspberry Pi OS Lite 64 bit: dalla cartella app della release verificata eseguire `sudo bash gestione/raspberry/install.sh`. L'installer richiede web_dist/index.html e verified.json nella directory padre di app. Conserva i dati in /var/lib/mtg-deck-studio e le release in /opt/mtg-deck-studio. Per Tailscale, `sudo bash /opt/mtg-deck-studio/current/gestione/raspberry/enable-remote.sh`. Il servizio Linux nativo non esegue automaticamente il fetch Git.
- Docker: impostare MTG_RELEASE_APP al percorso assoluto della cartella app verificata. Dalla radice del checkout eseguire `docker compose -f gestione/docker/compose.yaml build` (creazione immagine Docker, non build Angular), poi `docker compose -f gestione/docker/compose.yaml run --rm studio --profile server-lite --init-only` per le credenziali iniziali e `docker compose -f gestione/docker/compose.yaml up -d`. Non eliminare il volume mtg-data.

## Test senza build
```bash
python -m pip install -r requirements.txt -r requirements-web.txt
python -m gestione.check_sources
cd frontend
npm ci
npm test
npm run typecheck
```
GitHub Actions esegue questi controlli su Linux e Windows. I cinque test Python che richiedono asset compilati (test statico, avvio reale e tre verifiche health) e i browser Chromium restano obbligatori nel gate completo del daemon. Nessuna build eseguita o pubblicata da CI.

Il documento storico GUIDA_ESECUZIONE_4.48.1.md conserva i parametri dettagliati delle CLI precedenti; utilizzare i nuovi percorsi descritti qui e --help per il comando corrente.

## Setup APK e contatto bug (4.59.0)

Sul server Windows, nello stesso account che esegue il daemon, sincronizza il checkout e lancia:

1. `gestione/InstallaGenerazioneAPK.bat`: conferma le licenze; installa JDK 21, Node/npm se mancanti e Android SDK 35 / Build-Tools 35.0.0. Richiede Internet e winget se mancano JDK o Node. Può richiedere diversi GB. Se Node è già presente ma troppo vecchio, aggiornarlo. I percorsi sono salvati in `android-toolchain.json` nella cartella dati, non nel repository.
2. Riavvia il daemon una volta per caricare il codice nuovo. L'APK sarà generato in un processo separato solo dopo la release verificata e l'health positivo. Il log è in `android-release/build.log` nella cartella dati.
3. Per la ricezione delle segnalazioni, crea una password per app dall'account Google con verifica in due passaggi: https://myaccount.google.com/apppasswords. Esegui `gestione/ConfiguraEmailBug.bat`, digita l'indirizzo Gmail destinatario (nessun default) e la password per app. Il BAT verifica il login SMTP TLS e salva `bug-mail.json` nella cartella dati privata. Non invia un messaggio di prova. Non condividere il file o la password. Per disattivare: `python -m gestione.configure_bug_mail --disable`.
4. Apri **Info → Segnala un bug**: titolo, descrizione, email di risposta facoltativa e screenshot facoltativo. Limiti: 3 MB, PNG/JPEG/WebP non animati, 16 MP; ricodifica JPEG fino a 1600 px. Massimo 3 tentativi ogni 10 minuti per IP, 15 all'ora globali, 2 invii simultanei. I limiti risiedono nella memoria del processo e si azzerano al riavvio; proxy con IP condiviso condividono la quota.

I file di configurazione restano in `%LOCALAPPDATA%\MTGDeckStudio` (oppure `MTG_DATA_DIR`) e sono esclusi da Git e Docker. Proteggere l'account Windows e la cartella dati. Nessuna email privata nel frontend o nei sorgenti.
