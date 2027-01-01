# MTG Deck Studio Android — 4.57.0

## Architettura

Capacitor 7.6.11 porta nell'app Android lo stesso bundle Angular verificato dal daemon. Nessuna seconda implementazione del Life Counter, nessuna duplicazione del backend. La Home Android è locale; il Life Counter funziona anche alla prima apertura senza rete e salva la partita con il servizio Angular esistente. Schermo acceso e feedback aptico usano le API native Android quando l'app gira nel contenitore Capacitor.

La Home permette di aprire l'URL HTTPS del proprio server in una WebView Android separata, non esportata, priva del bridge Capacitor. Carica sempre la web app servita da Flask e usa la stessa origine per API, sessione e asset. Le navigazioni fuori origine non accedono alla WebView; i collegamenti HTTPS esterni aperti dall'utente passano al browser. Certificati non validi, HTTP e mixed content sono rifiutati. Non usare `server.url` o allowNavigation per il server di produzione. Non servono CORS, token speciali, permessi di archiviazione generali, porta pubblica o modifiche al daemon.

La partita del Life Counter locale Android è distinta da quella del sito/PWA (origini e storage differenti). La WebView online conserva la propria sessione; non condivide automaticamente cookie con Chrome. Per funzionalità di download non gestite dalla WebView (ad es. URL blob), usare il browser e accedere lì. Non è previsto aggiornamento OTA del codice nativo: si installa una nuova APK firmata con la stessa chiave per aggiornare la parte locale. La sezione online segue invece le release del daemon.

## Preparazione Windows

1. Installare Node.js 22, Android Studio Ladybug 2024.2.1 o successivo e SDK Android 35. Usare il JDK 21 incluso in Android Studio per Gradle. Riferimento: https://capacitorjs.com/docs/v7/updating/7-0.
2. Attendere che il daemon abbia attivato la release 4.57.0 e che `/api/health` riporti la versione. Il log indica la cartella della release verificata. Non lanciare `npm run build` nel checkout.
3. Aprire PowerShell nella radice del repository aggiornato e lanciare:

   ```powershell
   cd mobile\android
   npm ci
   npm run prepare:android -- "C:\Users\filip\AppData\Local\MTGDeckStudio\auto-restart\<id>\releases\<SHA>"
   npm run open
   ```

   Usare la cartella SHA contenente `verified.json` e `app/web_dist`, NON la sottocartella app né il checkout. Lo script controlla SHA e versione, copia il bundle in `www/`, genera il progetto Android ufficiale della versione Capacitor bloccata e applica i sorgenti in `native/`. Non avvia Angular né Gradle. Tutte le cartelle generate sono ignorate da Git. Non modificare la release del daemon; se una release vecchia è stata rimossa, usare una release verificata corrispondente alla versione del checkout.
4. In Android Studio attendere il Gradle Sync, selezionare un dispositivo o emulatore API 23+ con WebView aggiornata, poi Run. Per un APK di debug: Build > Generate App Bundles or APKs > Generate APKs, oppure:

   ```powershell
   cd android
   .\gradlew.bat assembleDebug
   ```

   Output: `android/app/build/outputs/apk/debug/app-debug.apk` (relativo a mobile/android). È solo una build Android locale, mai committata. Per una release distribuibile usare Generate Signed App Bundle or APK e conservare la chiave di firma in un luogo sicuro, fuori dal repository.
5. Sul telefono installare l'APK, attivare Tailscale, inserire il dominio HTTPS esatto di Tailscale Serve e aprire il server. In modalità aereo verificare Home > Life Counter offline, modificare PV, chiudere/riaprire l'app, verificare persistenza. Testare login, selezione file, navigazione indietro, Fold aperto/chiuso e rotazione.

## Manutenzione

Dalla 4.63 la versione Android è indipendente dalla versione Angular/backend; applicationId `it.mtgdeckstudio.app`. Il codice Gradle versionCode segue major*1.000.000 + minor*1.000 + patch. L'ID resta fisso. Per aggiornare APK, usare lo stesso certificato e la stessa applicationId. I sorgenti nativi sono in `native/`; rigenerare/sincronizzare con lo script, non committare modifiche al progetto generato. In caso di errore di generazione, eliminare solo `mobile/android/android/` e `mobile/android/www/` e rilanciare (conservare fuori da queste cartelle eventuali chiavi di firma). Il daemon non richiede SDK, Gradle né dipendenze mobile.

## 4.58.0 — Generazione e aggiornamenti automatici

Il supervisore web può avviare un processo Android separato dopo l'attivazione sana di una release. La prima volta è necessaria una configurazione dell'ambiente Android sul PC server:

- JDK 21 (Android Studio JBR oppure JAVA_HOME).
- Android SDK Platform 35 e SDK Build-Tools **35.0.0** (Android Studio > SDK Manager).
- Node.js/npm nel PATH dell'utente che esegue il daemon. ANDROID_HOME deve indicare l'SDK; su Windows viene cercata anche la posizione standard %LOCALAPPDATA%\Android\Sdk.

Dalla radice del checkout aggiornato, in PowerShell, con lo stesso account del daemon:

```powershell
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
python -m gestione.android_release --enable
```

Per l'avvio tramite Utilità di pianificazione, configura ANDROID_HOME e JAVA_HOME come variabili utente permanenti (oppure usa le posizioni standard rilevate automaticamente). Riavvia una volta il daemon dopo l'aggiornamento alla 4.58.0: un processo Python già avviato non ricarica il proprio codice. Poi la generazione è automatica anche quando non cambia la versione web ma il primo APK è ancora assente. Per disattivare ulteriori build: `python -m gestione.android_release --disable`.

Il processo Android copia gli asset **già verificati** in una cartella temporanea fuori dal checkout, esegue npm ci, Capacitor sync, Gradle assembleRelease, zipalign, firma e verifica APK (anche application ID e versione). Non aggiunge un passaggio obbligatorio alla verifica web. Una build fallita non modifica la release web né il precedente APK; riprova dopo cinque minuti. Il log è in `%LOCALAPPDATA%\MTGDeckStudio\android-release\build.log` (o MTG_DATA_DIR). Il risultato è pubblicato atomicamente solo se la release è ancora attiva, senza mai fare downgrade automatici.

La chiave PKCS12 viene creata al primo rilascio, nella cartella dati privata `android-release/signing/`, con password casuale separata. **Conserva un backup protetto di studio.p12 e password.txt; non cancellarli e non condividerli.** Il certificato deve restare identico per tutte le versioni. Un APK debug precedentemente installato usa normalmente una firma diversa: non potrà essere aggiornato direttamente. Non disinstallare l'app se vuoi conservare lo storage locale; prima salva i dati o usa una versione firmata con la stessa chiave. Nessuna chiave, password, APK o build è committata.

Dal sito: menu hamburger > **Scarica app Android**. Gli endpoint GET /api/android/latest e /api/android/download/{sha256} espongono esclusivamente metadati e APK pubblicato, anche prima del login, a chi può raggiungere il server; non espongono chiavi, log o dati personali. L'app locale Android controlla automaticamente il server HTTPS all'apertura e al ritorno in primo piano e periodicamente mentre la Home è visibile, oppure su richiesta. Confronta versionCode e certificato installato; propone il download nel browser soltanto per aggiornamenti compatibili. Il sistema Android richiede conferma per installare l'APK; nessuna installazione silenziosa e nessun aggiornamento dal Play Store. L'APK precedente resta disponibile se la nuova build non riesce.

## Setup automatico Windows (4.59.0)

Usare `gestione/InstallaGenerazioneAPK.bat` dal checkout aggiornato: installa le dipendenze SDK/JDK mancanti, registra i percorsi nella cartella dati e abilita la generazione. Nessuna build è prodotta dal BAT stesso. Riavviare il daemon una volta per caricare il nuovo codice; il rilascio APK continua a essere separato da quello web. La Home Android include anche il collegamento online alla pagina Info.

## 4.61.0 — Download mediante QR
Nel browser desktop, dalla barra superiore **Scarica app Android**; su schermo piccolo dal menu hamburger. Il QR usa l'indirizzo LAN o Tailscale del sito; per localhost, usa il dominio Tailscale configurato sul server, se disponibile. Nel desktop Tkinter, **App Android** permette di verificare un indirizzo HTTP/HTTPS del server e mostra il QR, precompilando il dominio Tailscale se configurato. Il telefono deve poter raggiungere lo stesso server. Il link stabile `/api/android/install` restituisce sempre l'ultimo APK pubblicato e verificato; se non esiste ancora, attendere il completamento della build. Nessun servizio QR esterno, nessuna build aggiuntiva nel checkout.

## 4.62.0 — Icone, accesso al QR e log Windows
Dalla Dashboard web o desktop, premere **Scarica APK (QR)** anche se l'APK è ancora in preparazione. Il QR diventa disponibile quando il server pubblica un APK verificato.
Le immagini originali sono in `assets/branding`; `python -m gestione.generate_brand_icons` rigenera le PNG sorgente per browser, PWA, desktop e Android (nessuna build). L'ICO originale serve al browser e a Windows. Le icone Android utilizzano risorse legacy per densità e adaptive separate; il progetto generato le riceve durante Capacitor sync.
I log della build Android sono UTF-8 anche su Windows con code page 1252. Il daemon continua a pubblicare solo APK firmati e verificati. L'avviso npm audit è distinto dall'errore di codifica: non eseguire npm audit fix direttamente nella release isolata.

## 4.63.0 — Versione Android indipendente e build più rapide

- Web 4.63.0, Android resta 4.62.0. Una modifica a editor, catalogo, mazzi, API o server non richiede un nuovo APK. La WebView online restituisce sempre la web app del server.
- Per pubblicare un aggiornamento del Life Counter offline, della Home Android, delle risorse condivise utilizzate offline, del bridge nativo o delle dipendenze Android, incrementare intenzionalmente la versione in `mobile/android/package.json`, nelle due voci del pacchetto root in `mobile/android/package-lock.json` e in `ANDROID_VERSION` in `frontend/src/app/core/config/version.ts`. I test controllano l'allineamento della versione Android, separatamente dalla web. Non incrementare la versione Android per modifiche solo web. Non è un rilevamento automatico delle dipendenze dei componenti.
- Se manca un APK valido, il daemon lo genera comunque dalla release web attiva verificata. Se la versione Android pubblicata è uguale o superiore, non avvia Gradle né npm Android e non forza reinstallazioni.
- Gradle usa il proprio User Home persistente (normalmente %USERPROFILE%/.gradle), il daemon e la cache di build locale, con due worker e heap JVM di 2 GiB. La cache riutilizza solo output riconosciuti compatibili da Gradle; il progetto temporaneo e l'APK restano isolati, la firma e le verifiche non vengono riutilizzate. Il file watcher Gradle è disattivato per i progetti temporanei.
- Il worker verifica periodicamente che la sua SHA sia ancora attiva e che la generazione sia abilitata. Se viene attivata una release diversa, interrompe i processi della build superata, attende il rilascio del lock e il supervisore seleziona l'ultima release sana. La creazione iniziale della chiave di firma viene lasciata terminare. Il vecchio APK verificato rimane disponibile; non viene annullata una build per una candidata non ancora attiva.
- Stato server (amministratore) mostra versione web, APK previsto/pubblicato, fase e tempo trascorso con aggiornamento ogni 5 secondi. Il file di stato e il log rimangono nella cartella dati, mai nel repository.
- **Riavviare il daemon una sola volta dopo l'attivazione e il pull della 4.63**, perché il supervisore Python in esecuzione non ricarica automaticamente il proprio codice. Non reinstallare SDK/JDK né rigenerare la firma.
