# MTG Deck Studio

Applicazione desktop Python/Tkinter e web Angular/Flask. Repository solo sorgenti.

- [Guida di avvio e aggiornamento](docs/GUIDA_ESECUZIONE.md)
- [Supervisore e rilascio verificato](docs/AUTO_RESTART.txt)
- [Architettura Angular](frontend/ARCHITECTURE.md)
- [Database](docs/DATABASE.txt)

## Struttura
- `gestione/`: tutti i comandi operativi Windows, Linux/Raspberry, Docker, backup, manutenzione, catalogo Spellbook e rilascio.
- `core/`, `desktop/`, `practice/`, `services/`, `shared/`, `webapp/`: moduli Python.
- `frontend/`: sorgenti Angular e test frontend.
- `tests/`: test Python e browser.
- `docs/`: documentazione; `docs/storico/` conserva documenti precedenti (percorsi e istruzioni non aggiornati).
- Gli entry point Python minimi nella radice e i due file requirements sono mantenuti per gli aggiornamenti di installazioni esistenti.

Windows: apri `gestione/AvviaStudio.bat` per scegliere il profilo oppure `gestione/AvviaServerWindows.bat` per il server gestito.

**Non compilare nel checkout e non committare web_dist/.** Il supervisore esporta ciascun commit in una release isolata, esegue il gate completo, verifica la salute e promuove solo release sane. Il checkout resta pulito.

## Configurazione Android e segnalazioni bug (4.59)

- Esegui `gestione/InstallaGenerazioneAPK.bat` sul server Windows, con lo stesso account del daemon. Installa la toolchain e abilita la generazione APK dopo il controllo health.
- Esegui `gestione/ConfiguraEmailBug.bat` per configurare il destinatario Gmail e la password per app **solo sul server**. La sezione Info appare nel menu e nella navigazione web.
- Dalla 4.60.0 l'unica cartella operativa è `gestione/`. Prima di migrare, arresta il daemon e sincronizza il checkout con `git pull --ff-only origin master`; riavvia dai BAT in `gestione/`. Gli entry point usati dalle attività pianificate e dal gate rimangono invariati.
