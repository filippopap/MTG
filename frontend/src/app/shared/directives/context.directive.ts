import { Directive, ElementRef, EventEmitter, HostBinding, HostListener, Input, OnDestroy, Output, booleanAttribute } from '@angular/core';
/** Right click / keyboard / touch context gesture. Opens on release after
 * 500 ms, so the finger cannot accidentally trigger the newly-opened menu.
 * A movement beyond 12 px cancels the gesture and preserves native scroll. */
@Directive({ selector: '[studioContext]', standalone: true })
export class ContextDirective implements OnDestroy {
    @Input({ transform: booleanAttribute })
    studioContext = true;
    @Input({ transform: booleanAttribute })
    studioHold = false;
    @HostBinding("attr.data-card-hold")
    get holdMarker() { return this.studioHold ? "" : null; }
    @Output()
    holdAction = new EventEmitter<{
        clientX: number;
        clientY: number;
    }>();
    @Output()
    contextAction = new EventEmitter<{
        clientX: number;
        clientY: number;
    }>();
    private timer: any;
    private start?: {
        x: number;
        y: number;
        id: number;
    };
    private armed = false;
    private lastTouch = 0;
    private cleanupClick?: () => void;
    constructor(private el: ElementRef<HTMLElement>) { }
    private cancel() { clearTimeout(this.timer); this.start = undefined; this.armed = false; }
    @HostListener('pointerdown', ['$event'])
    down(e: PointerEvent) { if (!e.isPrimary || e.button !== 0 || (!this.studioHold && (!this.studioContext || e.pointerType === 'mouse')))
        return; if (this.studioHold && this.el.nativeElement.parentElement?.closest('[data-card-hold]'))
        return; if (this.studioHold)
        e.stopPropagation(); this.cancel(); this.start = { x: e.clientX, y: e.clientY, id: e.pointerId }; this.timer = setTimeout(() => { if (this.start)
        this.armed = true; }, 500); }
    @HostListener('pointermove', ['$event'])
    move(e: PointerEvent) { if (this.start && (Math.hypot(e.clientX - this.start.x, e.clientY - this.start.y) > 12 || e.pointerId !== this.start.id))
        this.cancel(); }
    @HostListener('pointerup', ['$event'])
    up(e: PointerEvent) {
        if (!this.start || e.pointerId !== this.start.id)
            return;
        const opened = this.armed;
        this.cancel();
        if (!opened)
            return;
        this.lastTouch = Date.now();
        e.preventDefault();
        // Some mobile browsers synthesize a click after pointerup. Suppress that
        // one click even if its target became the context overlay.
        this.cleanupClick?.();
        let deadline: any;
        const cleanup = () => { clearTimeout(deadline); document.removeEventListener('click', block, true); document.removeEventListener('pointerdown', cleanup, true); this.cleanupClick = undefined; };
        const block = (ev: MouseEvent) => { ev.preventDefault(); ev.stopImmediatePropagation(); cleanup(); };
        this.cleanupClick = cleanup;
        document.addEventListener('click', block, true);
        document.addEventListener('pointerdown', cleanup, true);
        deadline = setTimeout(cleanup, 700);
        if (this.studioHold)
            this.holdAction.emit({ clientX: e.clientX, clientY: e.clientY });
        else
            this.contextAction.emit({ clientX: e.clientX, clientY: e.clientY });
    }
    @HostListener('pointercancel')
    @HostListener('pointerleave')
    @HostListener('dragstart')
    end() { this.cancel(); }
    @HostListener('contextmenu', ['$event'])
    menu(e: MouseEvent) {
        if (!this.studioContext && !this.studioHold)
            return;
        if (!this.studioContext) {
            if (this.start || Date.now() - this.lastTouch < 700)
                e.preventDefault();
            return;
        }
        e.preventDefault();
        e.stopPropagation();
        if (this.start) {
            this.armed = true;
            return;
        }
        if (Date.now() - this.lastTouch < 700)
            return;
        this.contextAction.emit(e);
    }
    @HostListener('keydown', ['$event'])
    key(e: KeyboardEvent) { if (this.studioContext && (e.key === 'ContextMenu' || e.shiftKey && e.key === 'F10')) {
        e.preventDefault();
        const r = this.el.nativeElement.getBoundingClientRect();
        this.contextAction.emit({ clientX: r.left, clientY: r.bottom });
    } }
    ngOnDestroy() { this.cancel(); this.cleanupClick?.(); }
}
