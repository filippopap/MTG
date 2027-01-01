# MTG Deck Studio

Applicazione desktop Python/Tkinter e web Angular/Flask. Repository solo sorgenti.

- [Guida di avvio e aggiornamento](docs/GUIDA_ESECUZIONE.md)
- [Supervisore e rilascio verificato](docs/AUTO_RESTART.txt)
- [Architettura Angular](frontend/ARCHITECTURE.md)
- [Database](docs/DATABASE.txt)

## Struttura
- `gestine/`: tutti i comandi operativi Windows, Linux/Raspberry, Docker, backup, manutenzione, catalogo Spellbook e rilascio.
- `core/`, `desktop/`, `practice/`, `services/`, `shared/`, `webapp/`: moduli Python.
- `frontend/`: sorgenti Angular e test frontend.
- `tests/`: test Python e browser.
- `docs/`: documentazione; `docs/storico/` conserva documenti precedenti (percorsi e istruzioni non aggiornati).
- Gli entry point Python minimi nella radice e i due file requirements sono mantenuti per gli aggiornamenti di installazioni esistenti.

Windows: apri `gestine/AvviaStudio.bat` per scegliere il profilo oppure `gestine/AvviaServerWindows.bat` per il server gestito.

**Non compilare nel checkout e non committare web_dist/.** Il supervisore esporta ciascun commit in una release isolata, esegue il gate completo, verifica la salute e promuove solo release sane. Il checkout resta pulito.
