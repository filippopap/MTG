# Modifiche v4.46.0 — riorganizzazione Angular

Base: `62a46c9219279b0099b83948396b3b26aec48525`. Un commit atomico.

- Aggiunti: 104
- Modificati: 12
- Rimossi dalle vecchie posizioni: 19

`A` = aggiunto, `M` = modificato, `D` = rimosso (le funzionalità sono state trasferite nelle nuove cartelle). Per coerenza con `git diff --name-status --no-renames`, un trasferimento viene rappresentato come D + A.

## Elenco integrale (percorsi dalla radice)

| Stato | Percorso |
|---|---|
| A | `AGENTS.md` |
| M | `core/version.py` |
| A | `frontend/ARCHITECTURE.md` |
| A | `frontend/CHANGESET_4.46.0.md` |
| M | `frontend/package-lock.json` |
| M | `frontend/package.json` |
| D | `frontend/src/app/analysis.ts` |
| A | `frontend/src/app/app.component.html` |
| A | `frontend/src/app/app.component.ts` |
| D | `frontend/src/app/app.ts` |
| D | `frontend/src/app/cards.ts` |
| D | `frontend/src/app/charts.ts` |
| D | `frontend/src/app/collection.ts` |
| D | `frontend/src/app/color-identities.ts` |
| D | `frontend/src/app/compare.ts` |
| A | `frontend/src/app/core/config/studio.constants.ts` |
| A | `frontend/src/app/core/config/version.ts` |
| A | `frontend/src/app/core/models/ui.models.ts` |
| A | `frontend/src/app/core/services/api.service.ts` |
| A | `frontend/src/app/core/services/studio.service.ts` |
| A | `frontend/src/app/core/services/visible-price.service.ts` |
| D | `frontend/src/app/deck-tools.ts` |
| D | `frontend/src/app/decks.ts` |
| D | `frontend/src/app/dialogs.ts` |
| A | `frontend/src/app/features/auth/login/login.component.html` |
| A | `frontend/src/app/features/auth/login/login.component.ts` |
| A | `frontend/src/app/features/collection/collection.component.html` |
| A | `frontend/src/app/features/collection/collection.component.ts` |
| A | `frontend/src/app/features/dashboard/dashboard.component.html` |
| A | `frontend/src/app/features/dashboard/dashboard.component.ts` |
| A | `frontend/src/app/features/decks/analysis/deck-analysis.component.html` |
| A | `frontend/src/app/features/decks/analysis/deck-analysis.component.ts` |
| A | `frontend/src/app/features/decks/deck-browser/deck-browser.component.html` |
| A | `frontend/src/app/features/decks/deck-browser/deck-browser.component.ts` |
| A | `frontend/src/app/features/decks/draw-calculator/draw-calculator.component.html` |
| A | `frontend/src/app/features/decks/draw-calculator/draw-calculator.component.ts` |
| A | `frontend/src/app/features/decks/editor/editor.component.html` |
| A | `frontend/src/app/features/decks/editor/editor.component.ts` |
| A | `frontend/src/app/features/decks/improve-deck/improve-deck.component.html` |
| A | `frontend/src/app/features/decks/improve-deck/improve-deck.component.ts` |
| A | `frontend/src/app/features/decks/statistics/statistics.component.html` |
| A | `frontend/src/app/features/decks/statistics/statistics.component.ts` |
| A | `frontend/src/app/features/practice/components/piece-counters/piece-counters.component.html` |
| A | `frontend/src/app/features/practice/components/piece-counters/piece-counters.component.ts` |
| A | `frontend/src/app/features/practice/practice.component.html` |
| A | `frontend/src/app/features/practice/practice.component.ts` |
| A | `frontend/src/app/features/research/research.component.html` |
| A | `frontend/src/app/features/research/research.component.ts` |
| A | `frontend/src/app/features/typical/typical.component.html` |
| A | `frontend/src/app/features/typical/typical.component.ts` |
| D | `frontend/src/app/gesture.ts` |
| A | `frontend/src/app/layout/header/header.component.html` |
| A | `frontend/src/app/layout/header/header.component.ts` |
| A | `frontend/src/app/layout/navigation/navigation.component.html` |
| A | `frontend/src/app/layout/navigation/navigation.component.ts` |
| A | `frontend/src/app/layout/status/status.component.html` |
| A | `frontend/src/app/layout/status/status.component.ts` |
| D | `frontend/src/app/practice.ts` |
| D | `frontend/src/app/probability.ts` |
| D | `frontend/src/app/research.ts` |
| A | `frontend/src/app/shared/components/art-gallery/art-gallery.component.html` |
| A | `frontend/src/app/shared/components/art-gallery/art-gallery.component.ts` |
| A | `frontend/src/app/shared/components/card-art/card-art.component.html` |
| A | `frontend/src/app/shared/components/card-art/card-art.component.ts` |
| A | `frontend/src/app/shared/components/card-details/card-details.component.html` |
| A | `frontend/src/app/shared/components/card-details/card-details.component.ts` |
| A | `frontend/src/app/shared/components/card-list/card-list.component.html` |
| A | `frontend/src/app/shared/components/card-list/card-list.component.ts` |
| A | `frontend/src/app/shared/components/card-tags/card-tags.component.html` |
| A | `frontend/src/app/shared/components/card-tags/card-tags.component.ts` |
| A | `frontend/src/app/shared/components/chart-bars/chart-bars.component.html` |
| A | `frontend/src/app/shared/components/chart-bars/chart-bars.component.ts` |
| A | `frontend/src/app/shared/components/context-menu/context-menu.component.html` |
| A | `frontend/src/app/shared/components/context-menu/context-menu.component.ts` |
| A | `frontend/src/app/shared/components/deck-compare/deck-compare.component.html` |
| A | `frontend/src/app/shared/components/deck-compare/deck-compare.component.ts` |
| A | `frontend/src/app/shared/components/hover-preview/hover-preview.component.html` |
| A | `frontend/src/app/shared/components/hover-preview/hover-preview.component.ts` |
| A | `frontend/src/app/shared/components/mana/mana.component.html` |
| A | `frontend/src/app/shared/components/mana/mana.component.ts` |
| A | `frontend/src/app/shared/components/oracle-text/oracle-text.component.html` |
| A | `frontend/src/app/shared/components/oracle-text/oracle-text.component.ts` |
| A | `frontend/src/app/shared/components/ownership/ownership.component.html` |
| A | `frontend/src/app/shared/components/ownership/ownership.component.ts` |
| A | `frontend/src/app/shared/components/tag-dots/tag-dots.component.html` |
| A | `frontend/src/app/shared/components/tag-dots/tag-dots.component.ts` |
| A | `frontend/src/app/shared/components/tag-filter/tag-filter.component.html` |
| A | `frontend/src/app/shared/components/tag-filter/tag-filter.component.ts` |
| A | `frontend/src/app/shared/components/toast/toast.component.html` |
| A | `frontend/src/app/shared/components/toast/toast.component.ts` |
| A | `frontend/src/app/shared/dialogs/dialog-host/dialog-host.component.html` |
| A | `frontend/src/app/shared/dialogs/dialog-host/dialog-host.component.ts` |
| A | `frontend/src/app/shared/dialogs/import/import-dialog.component.html` |
| A | `frontend/src/app/shared/dialogs/import/import-dialog.component.ts` |
| A | `frontend/src/app/shared/dialogs/layout/layout-dialog.component.html` |
| A | `frontend/src/app/shared/dialogs/layout/layout-dialog.component.ts` |
| A | `frontend/src/app/shared/dialogs/moxfield/moxfield-dialog.component.html` |
| A | `frontend/src/app/shared/dialogs/moxfield/moxfield-dialog.component.ts` |
| A | `frontend/src/app/shared/dialogs/search/search-dialog.component.html` |
| A | `frontend/src/app/shared/dialogs/search/search-dialog.component.ts` |
| A | `frontend/src/app/shared/directives/context.directive.ts` |
| A | `frontend/src/app/shared/directives/price-watch.directive.ts` |
| A | `frontend/src/app/shared/utils/card-utils.ts` |
| A | `frontend/src/app/shared/utils/chart-utils.ts` |
| A | `frontend/src/app/shared/utils/color-identities.ts` |
| A | `frontend/src/app/shared/utils/deck-value.ts` |
| A | `frontend/src/app/shared/utils/http-utils.ts` |
| A | `frontend/src/app/shared/utils/probability.ts` |
| A | `frontend/src/app/shared/utils/tag-selection.ts` |
| D | `frontend/src/app/state.ts` |
| D | `frontend/src/app/statistics.ts` |
| D | `frontend/src/app/tag-selection.ts` |
| D | `frontend/src/app/typical.ts` |
| D | `frontend/src/app/version.ts` |
| M | `frontend/src/main.ts` |
| M | `frontend/src/styles.css` |
| A | `frontend/src/styles/01-base.css` |
| A | `frontend/src/styles/02-layout-and-editor.css` |
| A | `frontend/src/styles/03-deck-analysis.css` |
| A | `frontend/src/styles/04-card-list.css` |
| A | `frontend/src/styles/05-practice-board.css` |
| A | `frontend/src/styles/06-dashboard-and-browser.css` |
| A | `frontend/src/styles/07-swap-preview.css` |
| A | `frontend/src/styles/08-tags-and-identity.css` |
| A | `frontend/src/styles/09-combo-and-ownership.css` |
| A | `frontend/src/styles/10-detail-panels.css` |
| A | `frontend/tests/architecture.cjs` |
| M | `frontend/tests/probability.cjs` |
| M | `frontend/tests/tag-selection.cjs` |
| M | `frontend/tsconfig.json` |
| M | `tests/test_angular_browser.py` |
| M | `tests/test_web_server.py` |
| M | `web_dist/3rdpartylicenses.txt` |
| M | `web_dist/index.html` |
| A | `web_dist/main-R5T2VZFV.js` |

## Verifiche

- `npm test`: controlli architetturali (37 componenti), 10 casi di probabilità, 8 controlli filtri tag.
- `npm run typecheck`: superato.
- `npm run build`: superato. Hash CSS invariato (stesse regole compilate).
- Test end-to-end con Flask/Chromium non eseguiti: Flask e il binario Chromium non sono presenti nell’ambiente di verifica.
- Nessuna modifica allo schema del database o agli endpoint API.
