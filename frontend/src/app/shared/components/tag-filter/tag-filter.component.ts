import { CommonModule } from '@angular/common';
import { Component, EventEmitter, Input, Output } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { TagSelection } from '@shared/utils/tag-selection';
@Component({ selector: 'studio-tag-filter', standalone: true, imports: [CommonModule, FormsModule], templateUrl: './tag-filter.component.html' })
export class TagFilter {
    private static serial = 0;
    radioName = 'tag-mode-' + ++TagFilter.serial;
    @Input()
    options: string[] = [];
    @Input()
    loadedOnly = false;
    @Input()
    value: TagSelection = { labels: [], mode: 'OR' };
    @Output()
    valueChange = new EventEmitter<TagSelection>();
    query = '';
    get visible() { return [...new Set([...this.options, ...this.value.labels])].filter(t => t.toLocaleLowerCase().includes(this.query.toLocaleLowerCase())).sort((a, b) => a.localeCompare(b)); }
    mode(mode: 'AND' | 'OR') { this.valueChange.emit({ ...this.value, mode }); }
    toggle(t: string) { this.valueChange.emit({ ...this.value, labels: this.value.labels.includes(t) ? this.value.labels.filter(x => x !== t) : [...this.value.labels, t] }); }
    clear() { this.valueChange.emit({ ...this.value, labels: [] }); this.query = ''; }
}
