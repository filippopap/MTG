# Release 4.60.0 — Pulizia compatibilità

- Rimossa la cartella di compatibilità precedente e quattro wrapper radice non utilizzati dal supervisore.
- Conservati gli entry point radice necessari ai task Windows, gate, Raspberry, Docker e avvio desktop.
- Nessuna build o configurazione privata modificata.
- Migrazione: arresto, pull fast-forward, riavvio dai BAT in gestione/.

## Rimossi

- `gestine/ArrestaServerWindows.bat`
- `gestine/Avvia.bat`
- `gestine/AvviaServerWindows.bat`
- `gestine/AvviaStudio.bat`
- `gestine/AvviaWeb.bat`
- `gestine/BackupServerWindows.bat`
- `gestine/CambiaProfiloServerWindows.bat`
- `gestine/ConfiguraAccessoRemotoWindows.bat`
- `gestine/ConfiguraAggiornamentiAutomatici.bat`
- `gestine/DisinstallaServerWindows.bat`
- `gestine/InstallaEDHPower.bat`
- `gestine/InstallaEDHPowerServerWindows.bat`
- `gestine/InstallaServerWindows.bat`
- `gestine/StatoServerWindows.bat`
- `gestine/__init__.py`
- `gestine/android_release.py`
- `gestine/auto_restart.py`
- `gestine/check_sources.py`
- `gestine/release_manager.py`
- `gestine/release_process.py`
- `gestine/server_admin.py`
- `gestine/server_host.py`
- `gestine/spellbook_catalog.py`
- `gestine/studio_launcher.py`
- `gestine/verify_release.py`
- `release_manager.py`
- `release_process.py`
- `spellbook_catalog.py`
- `studio_launcher.py`

## Modificati

- `README.md`
- `core/version.py`
- `docs/AUTO_RESTART.txt`
- `docs/GUIDA_ESECUZIONE.md`
- `frontend/package-lock.json`
- `frontend/package.json`
- `frontend/src/app/core/config/version.ts`
- `gestione/spellbook_catalog.py`
- `mobile/android/package-lock.json`
- `mobile/android/package.json`
- `tests/test_auto_restart.py`
- `tests/test_release_process.py`
- `tests/test_repository_layout.py`
- `tests/test_supervised_start.py`

## Aggiunti

- `docs/CHANGESET_4.60.0.md`
