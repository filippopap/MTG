# MTG Deck Studio 4.48.1 — guida di esecuzione e parametri

## 1. Quale server avviare?

Per l'uso attuale su Windows in LAN (ad esempio http://192.168.1.13:8000), usare
**AvviaWeb.bat**. È il punto di ingresso del supervisore LAN, che avvia il backend
Python Flask tramite Waitress e serve il frontend Angular compilato in
`web_dist/`. Non serve un secondo server Node/Angular per l'uso normale.
Non eseguire contemporaneamente due backend sulla stessa porta; non usare un
secondo processo concorrente sul database di produzione per fare prove.

| Scenario | Entrypoint |
|---|---|
| Desktop nativo Tkinter | `Avvia.bat` |
| Web Windows in LAN, con supervisore | `AvviaWeb.bat` |
| Server privato Windows persistente | `InstallaServerWindows.bat` (una volta), poi `AvviaServerWindows.bat` |
| Scelta interattiva dei quattro profili | `AvviaStudio.bat` |
| Sviluppo web con hot reload | `web_server.py` + `npm start` in terminali distinti |
| Linux/Raspberry installato come servizio | `raspberry/install.sh` + systemd |
| Container | `docker compose` |

### Primo avvio LAN (Windows)

1. Aprire CMD o PowerShell nella cartella del repository MTG.
2. Verificare che Git, Python 3.10+ (con Tkinter) e Node/npm siano installati.
   Il supervisore verifica anche Angular e Chromium; usare Node compatibile con Angular 20.3 (20.19+ della
   serie 20, 22.12+ della serie 22, oppure 24+) e npm.
3. Controllare le modifiche locali prima di aggiornare:

   ```powershell
   git status --short
   git pull --ff-only origin master
   ```

   Se ci sono modifiche locali, controllarle prima del pull; non sovrascriverle.
4. Se necessario, fermare l'istanza precedente. Avviare `AvviaWeb.bat` con
   doppio clic (o `.\AvviaWeb.bat` in PowerShell).
   Lo script avvia il supervisore. La prima verifica può richiedere alcuni minuti.
   La console mostra output, fasi, durata ed errori; ogni 15 secondi viene
   visualizzato un aggiornamento di avanzamento anche durante comandi silenziosi.
   Al primo avvio senza credenziali viene richiesta una password Web di 12–256
   caratteri; non è il PIN di Windows.
5. Sul PC: http://127.0.0.1:8000. Sugli altri dispositivi della stessa LAN:
   usare l'indirizzo IPv4 del PC (verificarlo con `ipconfig`), ad esempio
   http://192.168.1.13:8000. Se Windows chiede accesso firewall, autorizzare
   solamente la rete privata fidata. Non pubblicare la porta 8000 sul router.
6. Lasciare aperta la finestra del supervisore. `Ctrl+C` ferma il server.
   Dalla 4.48.0 serve un riavvio manuale una tantum del vecchio supervisore.
   In seguito non avviarne un altro: attendere la verifica e il prossimo rilascio.

### Supervisore, aggiornamenti Git e restart

 `ConfiguraAggiornamentiAutomatici.bat`: scelta 1 abilita download Git, 2 lo
disabilita. Ogni 60 secondi il supervisore verifica un nuovo commit pulito
sul branch master, locale o remoto (solo fast-forward). I file non committati
restano intatti e non vengono eseguiti in produzione.

1. Estrae il commit in una directory separata sotto la directory dati.
2. Crea un virtualenv isolato e installa dipendenze Python e Playwright.
3. Esegue `verify_release.py`: npm ci, test frontend, typecheck, build,
   unittest Python, Chromium Router ed Editor. GitHub Actions esegue la stessa
   pipeline su push e pull request.
4. Se la verifica fallisce non ferma il server attivo.
5. Se riesce, crea un backup DB pre-rilascio, avvia la candidata e verifica
   `/api/health` (DB, asset essenziali, versione e identità del worker). Su Windows il PID del redirector del virtualenv può differire; il supervisore verifica una prova di identità per avvio tramite loopback.
6. Solo dopo l'esito positivo registra la release attiva e aggiorna il checkout.
   In caso di health check fallito riavvia la precedente release verificata.
   Non riprova la stessa candidata non sana finché non cambia commit o
   viene riavviato il supervisore.

La prima attivazione non ha una precedente release verificata; se fallisce
non avvia alcun candidato non verificato. Se il primo health check fallisce,
il daemon resta attivo, registra il motivo e ritenta dopo almeno 5 minuti. Il rollback riguarda codice,
bundle e dipendenze, non ripristina automaticamente il database; il backup
rimane disponibile per un ripristino esplicito. Per copie ZIP senza Git usare
l'avvio diretto di web_server.py; il gate automatico richiede un repository.

```powershell
py -3 auto_restart.py --enable-git
py -3 auto_restart.py --disable-git
py -3 auto_restart.py --mode lan
py -3 auto_restart.py --mode managed --data-dir "D:\MTGData"
py -3 auto_restart.py --help
```

| Parametro | Significato |
|---|---|
| `--mode lan` | Default: profilo web-standard, LAN HTTP, porta 8000 |
| `--mode managed` | Legge configurazione privata di server_host.py |
| `--data-dir PATH` | Directory dati e configurazione del monitor |
| `--enable-git` / `--disable-git` | Alternativi, cambiano l'impostazione ed escono |
| `-h`, `--help` | Guida CLI |

Intervallo di polling: 60 s per Git, 2 s per processo. Log:
`<data-dir>/server-logs/auto-restart.log`. Salvare le partite prima di aggiornare:
il tavolo resta in memoria durante la navigazione Angular, non è un salvataggio
durabile attraverso un cambio di processo o un refresh completo.

## 2. Struttura runtime

- `core/`, `shared/`, `services/`: logica condivisa, dati, servizi; non sono server separati.
- `desktop/`: UI Tkinter; avviare con `mtg_studio.py`.
- `practice/`: logica del tavolo usata dall'applicazione; nessun processo separato.
- `webapp/server.py`: Flask API, sessioni e hosting SPA; entrypoint `web_server.py`.
- `frontend/`: Angular standalone con Router, componenti e servizi; usa le API Flask.
- `web_dist/`: output compilato, servito da Flask; non editare a mano.
- `windows/`, `raspberry/`: installazione, gestione processi e manutenzione.

| Sezione | URL relativo |
|---|---|
| Dashboard | /dashboard |
| Ricerca mazzi | /decks/search |
| I miei mazzi | /decks/mine |
| Gestione admin | /decks/admin |
| Mazzi tipici | /decks/typical |
| Editor | /decks/ID/editor |
| Collezione | /collection |
| Ricerca carte | /research |
| Tavolo di prova | /practice |
| Login | /login |

`/` porta alla dashboard. Le route protette rispettano i diritti utente.
Gli URL diretti sono serviti da Flask; l'ID dell'editor è l'ID numerico del mazzo.
Non occorre configurare un server per sezione.

## 3. Avvio Python da linea di comando

Installazione manuale (in alternativa ai BAT):

```powershell
py -3 -m pip install -r requirements.txt -r requirements-web.txt
py -3 web_server.py --help
```

Sostituire `py -3` con `python` se non è installato il Python Launcher;
su Linux usare `python3` o il Python del virtualenv.

Esempi (scegliere un solo processo):

```powershell
py -3 mtg_studio.py
py -3 studio_launcher.py --profile desktop
py -3 web_server.py --profile web-standard --lan --port 8000
py -3 web_server.py --profile server-lite --local-http --port 8000
py -3 web_server.py --profile server-performance --local-http --port 8000
py -3 web_server.py --profile server-performance --lan --port 8000
py -3 web_server.py --profile web-standard --port 8001 --data-dir "D:\MTGTest"
```

Questi avvii Web sono diretti, **senza supervisore**. Per accesso LAN privato
usare Lite/Performance con `--lan`; l'autenticazione privata rimane attiva
ma il traffico HTTP non è cifrato.

### Tutti i parametri pubblici di web_server.py

| Parametro | Significato |
|---|---|
| `-h`, `--help` | Mostra parametri ed esce |
| `--profile web-standard` / `standard` | Profilo Web standard, default |
| `--profile server-lite` | Privato, risorse limitate |
| `--profile server-performance` | Privato, più risorse |
| `--profile raspberry-pi` / `--raspberry-pi` | Alias legacy di server-lite |
| `--lan` | HTTP, bind 0.0.0.0, LAN fidata |
| `--local-http` | HTTP solo localhost, anche per profili privati |
| `--https-proxy` | HTTPS via proxy/tunnel, cookie sicuri; usare host esatto |
| `--listen-host 127.0.0.1` / `0.0.0.0` | Override bind (non usare 0.0.0.0 con local-http; per container) |
| `--port N` | 1–65535, default 8000 |
| `--data-dir PATH` | Directory DB, credenziali, cache e configurazioni |
| `--init-only` | Predispone credenziali, poi esce |
| `--reset-password` | Richiede nuova password proprietario interattivamente |
| `--allow-guests` | Abilita ospiti nei profili privati |
| `--allow-registration` | Abilita registrazione nei profili privati |
| `--allowed-host DOMINIO` | Allowlist ripetibile, anche via MTG_ALLOWED_HOSTS |

`--lan`, `--local-http`, `--https-proxy` sono mutuamente esclusivi.
Senza opzioni di rete il bind è localhost; i profili privati usano cookie HTTPS
per default, per utilizzo locale HTTP specificare `--local-http`.
Nel profilo standard ospiti e registrazione sono abilitati; i flag non li
disabilitano. Per la sola inizializzazione:

```powershell
py -3 web_server.py --profile server-lite --init-only
py -3 web_server.py --profile server-lite --reset-password --init-only
```

Eseguire il secondo comando soltanto se si vuole reimpostare la password.
Non mettere password in argomenti CLI.

### Risorse per profilo (costanti interne, non flag)

| Risorsa | Standard | Lite | Performance |
|---|---:|---:|---:|
| Thread Waitress | 8 | 4 | 12 |
| Worker anteprime | 3 | 1 | 4 |
| Sessioni | 256 | 24 | 256 |
| Connessioni | 100 | 32 | 128 |
| Limite cache prezzi | 0 | 4096 | 16384 |
| Batch bulk | 0 | 250 | 1000 |
| Intervallo richieste (s) | 0,12 | 0,25 | 0,12 |

`studio_launcher.py` accetta `--profile desktop|web-standard|server-lite|server-performance`
(default desktop), `--data-dir PATH`, `--help`; per le modalità Web inoltra
gli altri flag a web_server.py. Il desktop non accetta flag Web e usa
`MTG_DATA_DIR` per la directory dati.

## 4. Server persistente Windows (privato)

1. Fermare AvviaWeb.bat se usa la stessa porta.
2. Eseguire `InstallaServerWindows.bat`: crea il virtualenv in
   `<data-dir>/server-venv`, installa dipendenze, seleziona Lite/Performance,
   porta e avvio al login o all'avvio di Windows.
3. Per l'opzione pre-login serve la password effettiva dell'account Windows,
   non il PIN/Windows Hello. L'attività usa l'account corrente, non SYSTEM.
4. `AvviaServerWindows.bat` avvia l'attività pianificata. Se locale, aprire
   http://127.0.0.1:8000. Per accesso remoto privato configurare Tailscale con
   lo script dedicato (non fare port forwarding).
5. Verificare con `StatoServerWindows.bat`. I log sono in
   `<data-dir>/server-logs/`. Il backup automatico è pianificato giornalmente.

| BAT | Funzione |
|---|---|
| InstallaServerWindows.bat | Installazione/configurazione |
| AvviaServerWindows.bat | Avvio |
| ArrestaServerWindows.bat | Arresto |
| StatoServerWindows.bat | Stato |
| CambiaProfiloServerWindows.bat | Cambio profilo/porta |
| ConfiguraAccessoRemotoWindows.bat | Configurazione accesso privato Tailscale |
| BackupServerWindows.bat | Manutenzione e backup |
| DisinstallaServerWindows.bat | Rimozione attività pianificate |
| InstallaEDHPower.bat | Installazione facoltativa scorer EDHPower |
| InstallaEDHPowerServerWindows.bat | Installazione scorer nel virtualenv server |

Equivalente PowerShell: `powershell -NoProfile -File windows/server.ps1 -Action Status`.
Parametri disponibili:

- `-Action Install|Start|Stop|Status|Remote|Profile|Maintenance|Uninstall|Choose|EDHPower`
  (default Install).
- `-RequestedProfile server-lite|server-performance` (opzionale).
- Per i BAT usare lo stesso account e la stessa directory dati dell'installazione.

### server_host.py (gestore profilo)

Usare il Python del virtualenv server quando l'installazione è gestita.
`--data-dir PATH` è globale e precede il sottocomando; `--help` è disponibile
anche per ogni sottocomando.

```powershell
py -3 server_host.py show
py -3 server_host.py configure --profile server-performance --port 8000
py -3 server_host.py init
py -3 server_host.py run --log
py -3 server_host.py maintenance --log
```

| Sottocomando | Parametri |
|---|---|
| configure | `--profile server-lite\|server-performance`, `--port N`, `--remote-host nome.tailnet.ts.net` (opzionali; conserva valori non indicati) |
| show | Nessuno; JSON configurazione |
| init | Nessuno; inizializza credenziali |
| run | `--log` avvia supervisore gestito, senza flag avvio diretto in foreground; `--worker` interno, non avviarlo manualmente |
| maintenance | `--log` per log su file; backup (ultimi 7) e pulizia anteprime |

Il file di configurazione è `server-config.json` nella directory dati. Senza
remote host, server privato locale; con remote host, accesso HTTPS tramite
Tailscale già configurato. La modalità gestita disabilita ospiti e registrazione.
Per cancellare remote host utilizzare `--remote-host ""` da CMD (argomento vuoto),
dopo aver fermato il server e disattivato l'eventuale tunnel.

## 5. Sviluppo Angular: due terminali

Usare un database isolato se si lavora mentre il sito di produzione è attivo.
Il proxy predefinito è `http://127.0.0.1:8000` per /api; scegliere una porta
libera e adeguare il proxy se 8000 è occupata. Non lasciare modifiche
accidentali a proxy.conf.json nel commit.

Terminale A, nella radice:

```powershell
py -3 web_server.py --profile web-standard --port 8000 --data-dir "D:\MTGDev"
```

Terminale B:

```powershell
cd frontend
npm ci
npm start -- --host 127.0.0.1 --port 4200
```

Aprire http://127.0.0.1:4200. Angular CLI osserva i sorgenti e aggiorna la UI;
Flask serve le API. Se si modifica Python, riavviare il terminale A.
Non usare il dev server per hosting pubblico.

| Comando npm | Funzione |
|---|---|
| npm ci | Riproduce il lockfile |
| npm start | ng serve con proxy.conf.json |
| npm test | Test architettura, calcoli e tag |
| npm run typecheck | TypeScript senza emissione |
| npm run build | Compila in ../web_dist con hashing |
| npm exec -- ng serve --help | Tutti i parametri dev server della versione installata |
| npm exec -- ng build --help | Tutti i parametri builder della versione installata |

Esempi: `npm start -- --port 4201 --open`, `npm start -- --hmr=false`,
`npm run build -- --watch`, `npm run build -- --source-map=true`,
`npm run build -- --optimization=false`. Per sviluppo o build diagnostiche,
consultare inoltre `--host`, `--proxy-config`, `--live-reload`,
`--output-path`, `--output-hashing` negli help pertinenti. Questi sono
parametri Angular CLI, non del backend. Il file angular.json definisce la build
predefinita; non esiste una configurazione nominata production separata.
Per pubblicare, eseguire `npm test`, `npm run typecheck`, `npm run build`
senza override e committare i sorgenti assieme ai nuovi asset e index.html.

## 6. Dati, backup e moduli ausiliari

Default dati Windows: `%LOCALAPPDATA%\MTGDeckStudio`; Linux:
`~/.local/share/MTGDeckStudio`. Include studio.sqlite3, web_auth.json, cache,
backup, configurazioni e log; non committarli in Git.

```powershell
py -3 server_admin.py backup --keep 7
py -3 server_admin.py backup --keep 7 --out "D:\Backup"
py -3 server_admin.py prune-cache --max-mb 512
py -3 server_admin.py --help
```

| Parametro / sottocomando | Significato |
|---|---|
| --data-dir PATH | Globale; precede il comando |
| backup --keep N | Conserva N backup (default 7; 0 non ruota) |
| backup --out PATH | Directory di destinazione |
| prune-cache --max-mb N | Limite cache anteprime (default 512 MB) |
| restore SOURCE --confirm-stopped | Ripristina backup; obbligatorio fermare tutti i processi che usano il DB |
| restore --replace | Permette sostituzione di DB esistente |
| restore --restore-auth | Ripristina anche autenticazione dal backup |

Prima di restore, arrestare desktop, web, supervisore e manutenzione e salvare
una copia dei dati attuali. Controllare SOURCE e non usare --replace a cuor
leggero. Per importer Spellbook:

```powershell
py -3 spellbook_catalog.py --help
py -3 spellbook_catalog.py "D:\catalogo.json.gz" --data-dir "D:\MTGDev"
```

Accetta un file JSON/JSON.GZ opzionale (se omesso scarica il catalogo) e
`--data-dir PATH`. Per EDHPower usare gli installer facoltativi sopra.

### Ambiente

| Variabile | Uso |
|---|---|
| MTG_DATA_DIR | Directory dati alternativa |
| MTG_ALLOWED_HOSTS | Host ammessi, separati da virgola |
| MTG_ALLOW_GUESTS / MTG_ALLOW_REGISTRATION | 1 abilita nei profili privati non gestiti |
| MTG_EDHREC_ENABLED | 0 disabilita EDHREC, 1 abilita |
| MTG_AUTO_BRACKET | 0 disabilita calcolo automatico, 1 abilita |
| MTG_MOXFIELD_USER_AGENT | User agent del client Moxfield |
| SCRYCHECK_API_KEY / OTTERLY_API_KEY | Credenziali opzionali degli scorer |
| EDHPOWER_CHROMIUM_PATH | Percorso eseguibile Chromium per scorer |
| HTTPS_PROXY | Proxy HTTP client, quando richiesto |
| MTG_WEB_DIST / MTG_WATCH_PARENT | Variabili interne del supervisore; non impostare normalmente |

Non salvare token/API key nel repository. PowerShell, solo nella sessione
corrente: `$env:MTG_DATA_DIR = 'D:\MTGDev'`.

## 7. Raspberry Pi / Linux con systemd

Richiede sistema a 64 bit con systemd (Raspberry Pi OS Lite 64 bit).
Dalla cartella del repository:

```bash
sudo bash raspberry/install.sh
sudo systemctl status mtg-deck-studio
sudo journalctl -u mtg-deck-studio -f
sudo systemctl stop mtg-deck-studio
sudo systemctl start mtg-deck-studio
sudo systemctl restart mtg-deck-studio
```

L'installer crea il virtualenv e le release in /opt/mtg-deck-studio, mantiene
i dati in /var/lib/mtg-deck-studio, usa /etc/mtg-deck-studio/server.env e
installa anche il timer di manutenzione. Avvio privato su porta 8000, accesso
remoto tramite `sudo bash raspberry/enable-remote.sh` (Tailscale privato);
scorer opzionale `sudo bash raspberry/install-edhpower.sh`. Per aggiornare:
controllare Git, eseguire pull e rieseguire install.sh; il servizio usa una copia
della release, quindi un pull da solo non aggiorna l'installazione.
Il servizio systemd riparte in caso di errore, ma non usa il watcher Windows.

## 8. Docker

Dalla radice, con Docker Compose installato:

```bash
docker compose build
docker compose run --rm studio --profile server-lite --init-only
docker compose up -d
docker compose ps
docker compose logs -f studio
docker compose stop
```

Il volume mtg-data contiene i dati. Non eseguire `docker compose down -v` per
un normale arresto. Per aggiornare: `git pull --ff-only origin master`, poi
`docker compose up -d --build`. L'host espone 127.0.0.1:8000;
il profilo privato predefinito usa HTTPS tramite tunnel/proxy. Configurare
MTG_ALLOWED_HOSTS con l'host effettivo, non esporre direttamente su Internet.
MTG_SERVER_PROFILE (default server-lite) e MTG_EDHREC_ENABLED sono supportati
da compose.yaml; per ulteriori impostazioni modificare la configurazione
consapevolmente e usare `docker compose config` per verificarla.

## 9. Controlli operativi e diagnostica

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
Invoke-RestMethod http://127.0.0.1:8000/healthz
Invoke-RestMethod http://127.0.0.1:8000/api/session
Get-NetTCPConnection -LocalPort 8000 -State Listen
git log -1 --oneline
```

- Health: risposta status ok; sessione: profilo, versione e abilitazioni.
- Porta occupata: identificare il processo prima di fermarlo, non avviare duplicati.
- Se versione vecchia: controllare git log, log del supervisore e ricaricare
  il browser dopo avere salvato la partita.
- Un URL diretto come /collection deve aprire la SPA (o redirigere al login).
  /api/not-a-route deve restituire 404, non HTML dell'app.
- Per test automatici: `cd frontend`, `npm ci`, `npm test`,
  `npm run typecheck`, `npm run build`; dalla radice,
  `py -3 -m unittest tests.test_server_profiles tests.test_auto_restart`.
- Test router completo, con dipendenze Python e Playwright in ambiente di test:
  `py -3 -m pip install playwright`, `py -3 -m playwright install chromium`,
  `py -3 tests/test_angular_router_browser.py`.
  Può usare CHROMIUM_PATH per un Chromium esterno. Usa dati temporanei, non il DB reale.

## 10. Editor 4.48.1 e verifica completa

- Solo Ctrl+click seleziona/deseleziona più carte nelle quattro viste;
  il menu contestuale su una carta selezionata permette uno spostamento multiplo
  annullabile e conserva la sezione sorgente. Non c’è una barra aggiuntiva.
- La barra delle sezioni resta sticky.
- + Sezione crea una zona di pianificazione persistente per il mazzo, anche
  se vuota. Non modifica Main/Commander, legalità, power o tavolo di prova.
- Bulk edit precompila l'intera lista, usa intestazioni [Main], [Sideboard],
  [Nome personalizzato]. È sostitutivo, con conferma e Undo; nessun
  salvataggio parziale su nomi sconosciuti o revisione cambiata.
- Taglia (X) carte compare per Commander/Brawl sopra 100 carte (Main + Commander).
  In Commander torna Migliora mazzo a 100; sotto 100 è disabilitato. Il modello propone tagli nonland, senza comandanti e
  combo complete note; non garantisce un aumento reale del power. I tagli
  confermati vanno nel Maybeboard e sono annullabili. Se i candidati protetti
  non bastano mostra i tagli mancanti da scegliere a mano.
- Per eseguire il gate manuale su modifiche locali:

```powershell
py -3 -m pip install -r requirements.txt -r requirements-web.txt playwright
py -3 -m playwright install chromium
py -3 verify_release.py
```

La pipeline produce `web_dist` nel checkout di sviluppo; il daemon la esegue
su uno snapshot separato. Per le release conservate:
`<data-dir>/auto-restart/<id>/active-release.json`, `releases/<commit>/verify.log`.
I download pip/npm sono condivisi tra release dello stesso repository nella
cartella `<data-dir>/auto-restart/<id>/downloads/`; Playwright riusa la cache
versionata del browser. Gli ambienti e le build restano isolati per SHA.
La verifica usa timeout per fase e un limite globale di 6000 secondi per la
pipeline (esclusa la preparazione Python); i dettagli sono in `AUTO_RESTART.txt`.
Con PowerShell si può seguire l'ultimo log senza fermare il daemon:

```powershell
$log = Get-ChildItem "$env:LOCALAPPDATA\MTGDeckStudio\auto-restart" -Recurse -Filter verify.log |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
Get-Content $log.FullName -Tail 30 -Wait
```

Per una directory dati personalizzata, sostituire il percorso. Il supervisore
aggiornato non sostituisce il proprio processo: chiuderlo, eseguire
`git pull --ff-only origin master` con checkout pulito e riaprire AvviaWeb.
La CI esegue anche lo stesso gate su Windows con Python 3.13, mantenendo
il job Linux esistente. Su Windows, la chiusura esplicita delle connessioni
SQLite a fine transazione evita il lock dei database temporanei.
Il daemon conserva la precedente release verificata per rollback. Non modifica
la configurazione GitHub di protezione branch; per imporre il check a ogni merge,
configurare il required status check "verify" nelle impostazioni del repository.

