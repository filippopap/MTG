const COLORS: Record<string, string> = { W: '#eee0b3', U: '#64a9e3', B: '#a28bbf', R: '#e37d73', G: '#68bc93', C: '#a9bdc9', '?': '#73808e' };
export function chartRows(data: any, keys: string[], colors = false) { return keys.map(k => ({ label: k, value: Number(data?.[k] || 0), color: colors ? COLORS[k] : undefined })); }
