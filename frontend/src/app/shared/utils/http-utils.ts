export function params(values: Record<string, any>) { const q = new URLSearchParams(); for (const [k, v] of Object.entries(values)) {
    if (v == null)
        continue;
    for (const x of Array.isArray(v) ? v : [v])
        q.append(k, String(x));
} return '?' + q.toString(); }
