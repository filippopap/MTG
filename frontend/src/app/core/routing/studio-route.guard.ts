import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { Studio } from '@core/services/studio.service';
import { PAGE_PATHS, StudioPage } from './route-paths';

/** Validate the session before mounting a route, including on a direct URL. */
export const studioRouteGuard: CanActivateFn = async (route, state) => {
  const ui = inject(Studio);
  const router = inject(Router);
  await ui.init();
  const page = route.data['page'] as StudioPage;

  if (page === 'info') return true;
  if (page === 'login') return ui.auth() ? router.parseUrl(PAGE_PATHS.dashboard) : true;
  if (!ui.auth() && (!ui.guests() || page === 'my-decks' || page === 'admin-decks')) {
    return router.createUrlTree([PAGE_PATHS.login], { queryParams: { returnUrl: state.url } });
  }
  if (page === 'admin-decks' && !ui.administrator()) return router.parseUrl(PAGE_PATHS.dashboard);
  if (page === 'editor') {
    const id = Number(route.paramMap.get('id'));
    if (!Number.isSafeInteger(id) || id <= 0) return router.parseUrl(PAGE_PATHS['deck-search']);
    try {
      await ui.ensureDeck(id);
    } catch (error: any) {
      ui.toast(error?.message || 'Mazzo non disponibile', true);
      if (!ui.auth() && !ui.guests()) {
        return router.createUrlTree([PAGE_PATHS.login], { queryParams: { returnUrl: state.url } });
      }
      return router.parseUrl(ui.auth() ? PAGE_PATHS['my-decks'] : PAGE_PATHS['deck-search']);
    }
  }
  return true;
};
