import { Injectable, signal } from '@angular/core';

interface PriceMonitorContext {
    enabled(): boolean;
    currentCard(card: any): any;
    request(ids: string[]): Promise<any>;
}

/** Price refresh of cards visible in the viewport. No dependency on feature components. */
@Injectable({ providedIn: 'root' })
export class VisiblePriceService {
    readonly pricePatches = signal<Record<string, any>>({});
    private context?: PriceMonitorContext;
    configure(context: PriceMonitorContext) { this.context = context; }
    private watchedPrices = new Map<Element, () => any[]>();
    private visiblePrices = new Set<Element>();
    private priceObserver?: IntersectionObserver;
    private priceTimer: any;
    private priceInterval: any;
    private priceBusy = false;
    private priceRetry = new Map<string, number>();
    watchPrice(el: Element, cards: () => any[]) {
        if (!this.priceObserver) {
            this.priceObserver = new IntersectionObserver(entries => { for (const e of entries) {
                if (e.isIntersecting)
                    this.visiblePrices.add(e.target);
                else
                    this.visiblePrices.delete(e.target);
            } this.schedulePrices(); });
            this.priceInterval = setInterval(() => this.schedulePrices(), 15000);
        }
        this.watchedPrices.set(el, cards);
        this.priceObserver.observe(el);
        return () => { this.priceObserver?.unobserve(el); this.watchedPrices.delete(el); this.visiblePrices.delete(el); if (!this.watchedPrices.size) {
            clearInterval(this.priceInterval);
            clearTimeout(this.priceTimer);
            this.priceObserver?.disconnect();
            this.priceObserver = undefined;
        } };
    }
    schedulePrices() { clearTimeout(this.priceTimer); this.priceTimer = setTimeout(() => void this.flushPrices(), 350); }
    private async flushPrices() {
        if (this.priceBusy || document.visibilityState === 'hidden' || !this.context?.enabled())
            return;
        const now = Date.now() / 1000, ids = new Set<string>();
        for (const el of this.visiblePrices) {
            const cards = this.watchedPrices.get(el)?.() || [];
            for (const raw of cards) {
                const c = this.context!.currentCard(raw);
                if (!c?.id || c.unresolved || c.is_token || c._partner_pair || String(c.type || '').includes('Token'))
                    continue;
                if ((this.priceRetry.get(c.id) || 0) > now)
                    continue;
                const age = now - Number(c.market_checked_at || 0), attempt = now - Number(c.price_attempted_at || 0);
                if (attempt < 3600)
                    continue;
                if (c.price_scope !== 'oracle_min_positive' || (Number(c.price_eur) > 0 ? age >= 604800 : age >= 3600))
                    ids.add(c.id);
            }
        }
        const batch = [...ids].slice(0, 60);
        if (!batch.length)
            return;
        this.priceBusy = true;
        for (const id of batch)
            this.priceRetry.set(id, now + 60);
        try {
            const r = await this.context!.request(batch);
            if (r.retry) {
                for (const id of batch)
                    this.priceRetry.set(id, Date.now() / 1000 + 10);
            }
            else if (r.cards?.length) {
                this.pricePatches.update(old => ({ ...old, ...Object.fromEntries(r.cards.map((p: any) => [p.id, p])) }));
            }
        }
        catch { }
        finally {
            this.priceBusy = false;
            this.schedulePrices();
        }
    }
}
