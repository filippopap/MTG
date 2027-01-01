# MTG Deck Studio — regole di lavoro

- Prima di intervenire, verificare lo stato corrente del branch e individuare i file strettamente necessari.
- Ad ogni intervento comunicare al proprietario l'elenco completo dei file toccati con percorsi relativi alla radice e stato: aggiunto, modificato, rinominato o rimosso. Per i cambiamenti estesi, includere un manifest nel repository e il link al commit/diff.
- Distinguere codice sorgente, test, configurazioni e artefatti generati. Non dichiarare test non eseguiti.
- Non introdurre modifiche funzionali non richieste, non sovrascrivere cambiamenti locali o remoti e non modificare database e configurazioni personali senza richiesta esplicita.
- Nel frontend Angular usare componenti standalone per feature, template HTML esterni, componenti condivisi in `shared`, servizi in `core` e alias TypeScript. Fare riferimento a `frontend/ARCHITECTURE.md`.
- Verificare `npm test` e `npm run typecheck` quando cambia il frontend. Non compilare né committare `web_dist/`; la build e i test browser sono eseguiti soltanto nella pipeline di verifica della release isolata. Conservare gli entry point radice richiesti dai supervisori già installati.
