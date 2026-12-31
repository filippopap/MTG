// Stable recurrence for the hypergeometric distribution, normalized to one.
export function distribution(N: number, K: number, n: number) {
    const low = Math.max(0, n - (N - K)), high = Math.min(n, K), mode = Math.max(low, Math.min(high, Math.floor((n + 1) * (K + 1) / (N + 2)))), weights = new Map<number, number>();
    weights.set(mode, 1);
    for (let k = mode; k < high; k++)
        weights.set(k + 1, weights.get(k)! * (K - k) / (k + 1) * (n - k) / (N - K - n + k + 1));
    for (let k = mode; k > low; k--)
        weights.set(k - 1, weights.get(k)! * k / (K - k + 1) * (N - K - n + k) / (n - k + 1));
    const sum = [...weights.values()].reduce((a, b) => a + b, 0);
    return [...weights.entries()].map(([k, p]) => ({ k, p: p / sum })).sort((a, b) => a.k - b.k);
}
