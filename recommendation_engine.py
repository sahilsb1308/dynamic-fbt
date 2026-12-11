"""
Recommendation engine — reads co-occurrence table + product metadata.
Applies all guardrails and returns top N FBT suggestions for a given cart.
"""
import csv
from collections import defaultdict
from config import (
    TOP_N, WEIGHT_BEAUTY,
    PRICE_FLOOR, CART_AFFINITY_BOOST,
    COLD_START_SCORE, COLD_START_THRESHOLD,
    SCRATCHPAD, PRODUCTS_CSV
)

FINAL_SCORES_CSV = f"{SCRATCHPAD}/final_scores.csv"

BEAUTY_PAIRS = [
    {"lip liner", "lipstick"}, {"lip liner", "lip gloss"},
    {"primer", "foundation"}, {"foundation", "setting spray"},
    {"foundation", "concealer"}, {"mascara", "eyeliner"},
    {"blush", "highlighter"}, {"eyeshadow", "eyeliner"},
    {"bronzer", "blush"}, {"serum", "moisturizer"},
    {"toner", "moisturizer"}, {"cleanser", "toner"},
]

def load_cooccurrence():
    """Load pre-computed final_scores CSV; fallback to normalized_score if not available."""
    pairs = {}
    try:
        with open(FINAL_SCORES_CSV, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                key = (row["product_id_a"], row["product_id_b"])
                pairs[key] = {
                    "name_a": row["product_name_a"],
                    "name_b": row["product_name_b"],
                    "raw": float(row.get("raw_count", 0)),
                    "score": float(row["final_score"]),
                }
    except FileNotFoundError:
        pass
    return pairs

def load_products():
    products = {}
    try:
        with open(PRODUCTS_CSV, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                products[row["product_id"]] = row
    except FileNotFoundError:
        pass
    return products

def beauty_boost(type_a, type_b):
    a, b = type_a.lower(), type_b.lower()
    for pair in BEAUTY_PAIRS:
        if any(p in a for p in pair) and any(p in b for p in pair):
            return WEIGHT_BEAUTY
    return 0.0

def get_recommendations(cart_product_ids, cart_aov=None):
    pairs = load_cooccurrence()
    products = load_products()

    cart_ids = set(str(pid) for pid in cart_product_ids)
    cart_categories = set()
    for pid in cart_ids:
        p = products.get(pid, {})
        if p.get("product_type"):
            cart_categories.add(p["product_type"].lower())

    # Collect all candidates + how many cart items they pair with
    candidate_scores = defaultdict(lambda: {"base": 0.0, "affinity_count": 0, "name": ""})

    for (id_a, id_b), data in pairs.items():
        for cart_id in cart_ids:
            if cart_id == id_a:
                rec_id = id_b
                rec_name = data["name_b"]
                base_score = data["score"]
            elif cart_id == id_b:
                rec_id = id_a
                rec_name = data["name_a"]
                base_score = data["score"]
            else:
                continue

            if rec_id in cart_ids:
                continue

            candidate_scores[rec_id]["base"] = max(candidate_scores[rec_id]["base"], base_score)
            candidate_scores[rec_id]["affinity_count"] += 1
            candidate_scores[rec_id]["name"] = rec_name

    recommendations = []
    for rec_id, data in candidate_scores.items():
        p = products.get(rec_id, {})

        # Guardrail 1: inventory
        inventory = int(p.get("inventory_total", 1) or 1)
        if inventory <= 0:
            continue

        # Guardrail 2: status
        if p.get("status", "active") != "active":
            continue

        # Guardrail 3: category diversity
        rec_type = p.get("product_type", "").lower()
        if rec_type and rec_type in cart_categories:
            continue

        price = float(p.get("avg_price", 0) or 0)

        # Cold start: if pre-computed score is near floor, use flat 0.5
        base = data["base"]
        if data["base"] < COLD_START_THRESHOLD / 1000:  # pre-computed scores are 0-1
            base = COLD_START_SCORE

        # Cart affinity boost: ×1.5 if pairs with multiple cart items
        if data["affinity_count"] > 1:
            base = min(1.0, base * CART_AFFINITY_BOOST)

        # Beauty boost on top of pre-computed score
        boost = 0.0
        for cart_id in cart_ids:
            cart_p = products.get(cart_id, {})
            boost = max(boost, beauty_boost(cart_p.get("product_type", ""), rec_type))

        final_score = round(min(1.0, base + boost * 0.1), 4)  # small runtime beauty nudge

        recommendations.append({
            "product_id": rec_id,
            "product_name": data["name"] or p.get("title", rec_id),
            "product_type": rec_type,
            "price": price,
            "inventory": inventory,
            "final_score": final_score,
            "affinity_count": data["affinity_count"],
        })

    recommendations.sort(key=lambda x: -x["final_score"])
    return recommendations[:TOP_N]


if __name__ == "__main__":
    # Quick test
    cart = input("Enter comma-separated product IDs: ").strip().split(",")
    cart = [c.strip() for c in cart]
    aov = float(input("Cart AOV (total value, e.g. 800): ") or 0)
    recs = get_recommendations(cart, aov or None)
    print(f"\nTop {len(recs)} recommendations:")
    for r in recs:
        print(f"  [{r['final_score']}] {r['product_name']} (₹{r['price']}) — paired with {r['affinity_count']} cart item(s)")
