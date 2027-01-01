# Health check e primo avvio Windows

Versione applicativa invariata. Il supervisore verifica il worker tramite una
prova HMAC per avvio su loopback (o il PID esatto per release compatibili
precedenti), mantenendo verifica di versione, DB, asset e processo vivo.
Non restituisce il segreto nel JSON. Il primo health check fallito non restituisce
un child già arrestato e non tenta di avviare None; retry dopo almeno 5 minuti.
La pipeline ora include un avvio reale Waitress con un virtualenv.

| Stato | Percorso |
|---|---|
| M | `auto_restart.py` |
| M | `release_manager.py` |
| A | `core/health_identity.py` |
| M | `webapp/server.py` |
| M | `verify_release.py` |
| M | `tests/test_auto_restart.py` |
| M | `tests/test_editor_features.py` |
| A | `tests/test_supervised_start.py` |
| M | `AUTO_RESTART.txt` |
| M | `GUIDA_ESECUZIONE.md` |
| A | `CHANGESET_HEALTH_WINDOWS.md` |

Nessuna modifica a frontend, bundle, schema o dati personali.
