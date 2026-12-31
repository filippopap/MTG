export type TagSelection = {
    labels: string[];
    mode: 'AND' | 'OR';
};
export function matchesTags(card: any, selection: TagSelection) { const labels = selection.labels; if (!labels.length)
    return true; const have = new Set<string>(card?.role_tags || []); return selection.mode === 'AND' ? labels.every(t => have.has(t)) : labels.some(t => have.has(t)); }
