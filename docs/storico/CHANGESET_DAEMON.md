# Supervisore MTG — avanzamento e compatibilità Windows

Versione applicativa invariata: 4.48.1. La revisione del supervisore è identificata dal commit Git.

- Output in tempo reale, tempi, heartbeat e timeout; log corrente e precedente.
- Cache download pip/npm, prefer-offline, cache versionata Playwright; ambienti installati e build isolati.
- Nessun bypass del gate o del controllo health/rollback.
- Correzione del blocco SQLite Windows: chiusura a fine transazione con commit/rollback invariati.
- Test backup: controllo modalità POSIX solo dove supportato.
- Test asincrono auto-bracket sincronizzato senza dipendere dalla velocità del PC.
- Job aggiuntivo Windows/Python 3.13 in GitHub Actions.

## File del commit

| Stato | Percorso | Motivo |
|---|---|---|
| M | `AvviaWeb.bat` | Messaggio avanzamento |
| M | `auto_restart.py` | Stato primo avvio, errori/retry e health |
| M | `release_manager.py` | Log live, cache download, preparazione |
| A | `release_process.py` | Runner subprocess, heartbeat e timeout |
| M | `verify_release.py` | Fasi del gate e timeout |
| M | `core/catalog.py` | Chiusura deterministica connessioni SQLite |
| M | `tests/test_auto_restart.py` | Gate fallito e log precedente |
| A | `tests/test_release_process.py` | Output, timeout, cache |
| A | `tests/test_catalog_connections.py` | Commit, rollback, chiusura |
| M | `tests/test_web_server.py` | Test asincrono deterministico |
| M | `tests/test_raspberry_server.py` | Permessi POSIX solo su POSIX |
| M | `.github/workflows/verify.yml` | Job Windows aggiuntivo |
| M | `AUTO_RESTART.txt` | Guida diagnostica |
| M | `GUIDA_ESECUZIONE.md` | Guida diagnostica |
| A | `CHANGESET_DAEMON.md` | Registro file |

Sorgenti e bundle Angular invariati. Nessuna modifica diretta a dati personali o schema SQLite.
