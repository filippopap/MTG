import { Routes } from '@angular/router';
import { PAGE_PATHS, StudioPage } from '@core/routing/route-paths';
import { studioRouteGuard } from '@core/routing/studio-route.guard';

const path = (page: StudioPage) => PAGE_PATHS[page].slice(1);
const routeData = (page: StudioPage) => ({ page });

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: path('dashboard') },
  { path: path('dashboard'), title: 'Dashboard · MTG Deck Studio', data: routeData('dashboard'), canActivate: [studioRouteGuard],
    loadComponent: () => import('@features/dashboard/dashboard.component').then(m => m.Dashboard) },
  { path: path('deck-search'), title: 'Ricerca mazzo · MTG Deck Studio', data: { page: 'deck-search', mode: 'deck-search' }, canActivate: [studioRouteGuard],
    loadComponent: () => import('@features/decks/deck-browser/deck-browser.component').then(m => m.DeckBrowser) },
  { path: path('my-decks'), title: 'I miei mazzi · MTG Deck Studio', data: { page: 'my-decks', mode: 'my-decks' }, canActivate: [studioRouteGuard],
    loadComponent: () => import('@features/decks/deck-browser/deck-browser.component').then(m => m.DeckBrowser) },
  { path: path('admin-decks'), title: 'Amministrazione mazzi · MTG Deck Studio', data: { page: 'admin-decks', mode: 'admin-decks' }, canActivate: [studioRouteGuard],
    loadComponent: () => import('@features/decks/deck-browser/deck-browser.component').then(m => m.DeckBrowser) },
  { path: path('typical'), title: 'Mazzi tipici · MTG Deck Studio', data: routeData('typical'), canActivate: [studioRouteGuard],
    loadComponent: () => import('@features/typical/typical.component').then(m => m.Typical) },
  { path: path('editor'), title: 'Editor mazzo · MTG Deck Studio', data: routeData('editor'), canActivate: [studioRouteGuard],
    loadComponent: () => import('@features/decks/editor/editor.component').then(m => m.Editor) },
  { path: path('collection'), title: 'Collezione · MTG Deck Studio', data: routeData('collection'), canActivate: [studioRouteGuard],
    loadComponent: () => import('@features/collection/collection.component').then(m => m.Collection) },
  { path: path('research'), title: 'Ricerca carte · MTG Deck Studio', data: routeData('research'), canActivate: [studioRouteGuard],
    loadComponent: () => import('@features/research/research.component').then(m => m.Research) },
  { path: path('practice'), title: 'Tavolo di prova · MTG Deck Studio', data: routeData('practice'), canActivate: [studioRouteGuard],
    loadComponent: () => import('@features/practice/practice-route/practice-route.component').then(m => m.PracticeRoute) },
  { path: path('life-counter'), title: 'Life counter · MTG Deck Studio', data: routeData('life-counter'), canActivate: [studioRouteGuard],
    loadComponent: () => import('@features/life-counter/life-counter.component').then(m => m.LifeCounter) },
  { path: path('info'), title: 'Info · MTG Deck Studio', data: routeData('info'), canActivate: [studioRouteGuard],
    loadComponent: () => import('@features/info/info.component').then(m => m.Info) },
  { path: path('login'), title: 'Accedi · MTG Deck Studio', data: routeData('login'), canActivate: [studioRouteGuard],
    loadComponent: () => import('@features/auth/login/login.component').then(m => m.Login) },
  { path: '**', redirectTo: path('dashboard') }
];
