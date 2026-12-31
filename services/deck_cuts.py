"""Suggest reversible Main cuts with a bounded local heuristic."""
from core.collection_data import type_front
from services.deck_improve import protected_combo_cards
from services.power_model import measure
from services.deck_power import land_back

def excess(entries, fmt):
    return max(0, sum(q for _, z, q in entries if z in ("Mazzo", "Comandante")) - 100) if fmt in ("Commander", "Brawl") else 0

def suggest_cuts(entries, fmt, remote=None):
    n = excess(entries, fmt)
    if not n:
        return []
    protected = protected_combo_cards(entries, remote)
    # First preserve known combos, commanders and land count. Rank remaining
    # nonlands by their marginal contribution to the existing local model.
    base = measure(entries, remote)["value"]
    ranked = []
    eligible=[(c,q) for c,z,q in entries if z=="Mazzo" and c["id"] not in protected and "Land" not in type_front(c) and not land_back(c)]
    # Bound expensive marginal scoring for pathological imported lists.
    for c,q in sorted(eligible,key=lambda x:(-float(x[0].get("cmc") or 0),x[0]["name"].casefold()))[:150]:
        z="Mazzo"
        revised = [(x, zone, qty - 1 if x["id"] == c["id"] and zone == z else qty) for x, zone, qty in entries]
        after = measure([(x, zone, qty) for x, zone, qty in revised if qty > 0], remote)["value"]
        delta = round(after - base, 2) if after is not None and base is not None else None
        ranked.append((delta if delta is not None else -999, c["name"].casefold(), c, q, delta))
    result = []
    for _, _, c, q, delta in sorted(ranked, key=lambda x: (-x[0], x[1], x[2]["id"])):
        take = min(n, q)
        result.append({"card": c, "quantity": take, "delta": delta, "reason": "Contributo marginale stimato dal modello locale; terre e combo note protette."})
        n -= take
        if n <= 0:
            break
    return result
