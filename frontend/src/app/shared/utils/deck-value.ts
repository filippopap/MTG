export function price(c: any, foil = false) { const n = foil ? c?.price_foil_eur : c?.price_eur; return n == null || n === '' ? '—' : Number(n).toLocaleString('it-IT', { style: 'currency', currency: 'EUR' }); }
export function compactSummary(rows: any[], columns: string[]) { let qty = 0, known = 0, total = 0; for (const e of rows) {
    const q = Number(e.quantity ?? 1);
    qty += q;
    const n = e.card?.price_eur;
    if (n != null && n !== '' && Number.isFinite(Number(n)) && Number(n) >= 0) {
        known += q;
        total += Number(n) * q;
    }
} return String(qty) + (columns.includes('Cardmarket €') ? ' · ' + (known ? price({ price_eur: total }) : '—') + (known > 0 && known < qty ? ' (parz.)' : '') : ''); }
/** Sum the exact catalog unit prices shown in a list, weighted by its quantities.
 * Unknown prices are excluded, never interpreted as zero. */
export function listValue(rows: any[], quantity: 'quantity' | 'owned' | 'single' = 'quantity') {
    let copies = 0, quoted = 0, cents = 0;
    for (const e of rows) {
        const qty = quantity === 'single' ? 1 : Number(e[quantity] ?? 1);
        if (!Number.isFinite(qty) || qty < 0)
            continue;
        copies += qty;
        const n = e.card?.price_eur;
        if (n != null && n !== '' && Number.isFinite(Number(n)) && Number(n) >= 0) {
            quoted += qty;
            cents += Math.round(Number(n) * 100) * qty;
        }
    }
    return { copies, quoted, amount: quoted ? price({ price_eur: cents / 100 }) : '—', partial: quoted < copies };
}
