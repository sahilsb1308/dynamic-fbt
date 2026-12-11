"""
Reads co-occurrence + CF scores + weekly snapshots, calculates full final_score per pair,
rewrites the Co-occurrence Table sheet sorted by final_score descending.

Formula:
  final_score = (normalized_cooccurrence * 0.35)
              + (cf_score * 0.30)
              + (trend_score * 0.15)
              + beauty_boost  # returns WEIGHT_BEAUTY (0.20) or 0.0
"""
import csv
import os
from collections import defaultdict
from config import COOCCURRENCE_CSV, WEEKLY_CSV, PRODUCTS_CSV, CF_CSV, FINAL_SCORES_CSV, SHEET_COOCCURRENCE
from sheets_helper import get_service, overwrite_sheet
from recommendation_engine import beauty_boost


def load_products():
    products = {}
    try:
        with open(PRODUCTS_CSV, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                products[row["product_id"]] = row
    except FileNotFoundError:
        pass
    return products


def load_weekly_snapshots():
    """Return {(id_a, id_b): {week_label: count}} with sorted pair keys."""
    weekly = defaultdict(lambda: defaultdict(float))
    try:
        with open(WEEKLY_CSV, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                key = tuple(sorted([row["product_id_a"], row["product_id_b"]]))
                weekly[key][row["week_start"]] += float(row["pair_count"])
    except FileNotFoundError:
        print("  Warning: weekly_snapshots.csv not found — trend score will be 0")
    return weekly


def compute_trend_scores(weekly):
    """
    For each pair, compare last-4-weeks sum vs prior-8-weeks sum.
    Returns {pair_key: trend_score (0.0-1.0)}.
    """
    # Find all week labels across all pairs
    all_weeks = sorted({w for pair in weekly.values() for w in pair.keys()})
    if len(all_weeks) < 2:
        return {}

    recent_weeks = set(all_weeks[-4:])
    older_weeks = set(all_weeks[-12:-4]) if len(all_weeks) >= 12 else set(all_weeks[:-4])

    ratios = {}
    for key, week_counts in weekly.items():
        recent_sum = sum(week_counts.get(w, 0) for w in recent_weeks)
        older_sum = sum(week_counts.get(w, 0) for w in older_weeks)
        # trend_ratio > 1 means rising, < 1 means declining
        ratios[key] = recent_sum / (older_sum + 1.0)

    max_ratio = max(ratios.values()) if ratios else 1.0
    return {k: round(v / max_ratio, 4) for k, v in ratios.items()}


def load_cf_scores():
    """Load CF scores: {(id_a, id_b): cf_score} with sorted keys."""
    cf = {}
    if not os.path.exists(CF_CSV):
        print("  Warning: cf_scores.csv not found — CF score will be 0 (run cf_pipeline.py first)")
        return cf
    with open(CF_CSV, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = tuple(sorted([row["product_id_a"], row["product_id_b"]]))
            cf[key] = float(row["cf_score"])
    print(f"  {len(cf):,} pairs with CF scores")
    return cf


def run():
    print("Loading data...", flush=True)
    products = load_products()
    weekly = load_weekly_snapshots()
    cf_scores = load_cf_scores()

    print(f"  {len(weekly):,} unique pairs in weekly snapshots", flush=True)
    trend_scores = compute_trend_scores(weekly)
    print(f"  Trend scores computed for {len(trend_scores):,} pairs", flush=True)

    rows = []
    with open(COOCCURRENCE_CSV, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            pid_a = row["product_id_a"]
            pid_b = row["product_id_b"]
            norm = float(row["normalized_score"])
            raw = float(row.get("raw_count") or row.get("raw_cooccurrence") or 0)

            type_a = products.get(pid_a, {}).get("product_type", "")
            type_b = products.get(pid_b, {}).get("product_type", "")
            b_boost = beauty_boost(type_a, type_b)

            pair_key = tuple(sorted([pid_a, pid_b]))
            trend = trend_scores.get(pair_key, 0.0)
            cf = cf_scores.get(pair_key, 0.0)

            # Full weighted formula
            final = round((norm * 0.35) + (cf * 0.30) + (trend * 0.15) + b_boost, 4)

            rows.append({
                "product_id_a": pid_a,
                "product_name_a": row["product_name_a"],
                "product_id_b": pid_b,
                "product_name_b": row["product_name_b"],
                "raw_count": raw,
                "normalized_score": norm,
                "cf_score": cf,
                "trend_score": trend,
                "beauty_boost": round(b_boost, 2),
                "final_score": final,
            })

    rows.sort(key=lambda x: -x["final_score"])

    print(f"\nCalculated final scores for {len(rows):,} pairs.")
    print("Top 10:")
    for r in rows[:10]:
        print(f"  [{r['final_score']}] {r['product_name_a']} + {r['product_name_b']}  "
              f"(co={r['normalized_score']}, cf={r['cf_score']}, trend={r['trend_score']}, beauty={r['beauty_boost']})")

    service = get_service()
    sheet_rows = [["product_id_a", "product_name_a", "product_id_b", "product_name_b",
                   "raw_count", "normalized_score", "cf_score", "trend_score", "beauty_boost", "final_score"]]
    for r in rows:
        sheet_rows.append([
            r["product_id_a"], r["product_name_a"],
            r["product_id_b"], r["product_name_b"],
            r["raw_count"], r["normalized_score"],
            r["cf_score"], r["trend_score"], r["beauty_boost"], r["final_score"]
        ])

    # Save local CSV for recommendation engine to read at runtime
    with open(FINAL_SCORES_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["product_id_a", "product_name_a", "product_id_b", "product_name_b",
                         "raw_count", "normalized_score", "cf_score", "trend_score",
                         "beauty_boost", "final_score"])
        for r in rows:
            writer.writerow([
                r["product_id_a"], r["product_name_a"],
                r["product_id_b"], r["product_name_b"],
                r["raw_count"], r["normalized_score"],
                r["cf_score"], r["trend_score"], r["beauty_boost"], r["final_score"]
            ])
    print(f"Saved local CSV: {FINAL_SCORES_CSV}")

    print(f"\nPushing {len(rows):,} rows to sheet...", flush=True)
    overwrite_sheet(service, SHEET_COOCCURRENCE, sheet_rows)
    print("Done. Sheet now has 10 columns with full scoring, sorted by final_score descending.")


if __name__ == "__main__":
    run()
