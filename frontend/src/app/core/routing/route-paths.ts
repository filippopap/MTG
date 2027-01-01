/** Public SPA paths. Keep Flask's explicit deep-link allowlist in sync. */
export const PAGE_PATHS = {
  dashboard: '/dashboard',
  'deck-search': '/decks/search',
  'my-decks': '/decks/mine',
  'admin-decks': '/decks/admin',
  editor: '/decks/:id/editor',
  collection: '/collection',
  research: '/research',
  typical: '/decks/typical',
  practice: '/practice',
  'life-counter': '/life-counter',
  info: '/info',
  login: '/login'
} as const;

export type StudioPage = keyof typeof PAGE_PATHS;

export function isStudioPage(page: string): page is StudioPage {
  return Object.prototype.hasOwnProperty.call(PAGE_PATHS, page);
}

export function pageUrl(page: StudioPage, deckId?: number): string {
  if (page !== 'editor') return PAGE_PATHS[page];
  if (!Number.isSafeInteger(deckId) || (deckId ?? 0) <= 0) return PAGE_PATHS['deck-search'];
  return PAGE_PATHS.editor.replace(':id', String(deckId));
}

/** Keep login return URLs in this app; never navigate to an external URL. */
export function validReturnUrl(url: string | null): url is string {
  if (!url || !url.startsWith('/') || url.startsWith('//')) return false;
  const pathname = url.split(/[?#]/, 1)[0];
  return pathname !== PAGE_PATHS.login && (
    Object.values(PAGE_PATHS).some(p => p !== PAGE_PATHS.editor && p === pathname) ||
    /^\/decks\/[1-9]\d*\/editor$/.test(pathname)
  );
}
