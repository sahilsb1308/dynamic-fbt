"""
End-to-end FBT pipeline orchestrator.
Run manually or via GitHub Actions cron every Sunday.

Steps:
  1. Refresh Shopify token
  2. Sync product metadata (Shopify → sheet + local CSV)
  3. Weekly delta (add 7 new days, drop 365-372 day-old pairs → sheet + local CSV)
  4. Collaborative filtering (365-day customer co-purchases → CF CSV)
  5. Final score calculation (co-occ + CF + trend → sheet)
  6. Top bestsellers (revenue ranking → sheet)
  7. Fix product names (correct stale names from line_items)
  8. Format all sheet tabs
"""
import sys
import os
import time
import subprocess
import requests
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
PYTHON = sys.executable


def refresh_shopify_token():
    """Fetch a fresh Shopify token and inject it into the process environment."""
    from config import TOKEN_GENERATE_URL, TOKEN_GENERATE_KEY
    resp = requests.post(
        TOKEN_GENERATE_URL,
        headers={"Authorization": TOKEN_GENERATE_KEY, "Content-Type": "application/json"},
        json={"scopes": ["read_all_orders", "read_products", "read_inventory", "read_orders"]},
        timeout=30,
    )
    resp.raise_for_status()
    token = resp.json()["data"]["token"]
    os.environ["SHOPIFY_TOKEN"] = token
    print(f"  Token refreshed (len={len(token)})")
    return token


def step(name, script):
    print(f"\n{'='*60}")
    print(f"  {name}")
    print(f"{'='*60}")
    t0 = time.time()
    result = subprocess.run(
        [PYTHON, os.path.join(HERE, script)],
        check=True,
    )
    elapsed = time.time() - t0
    print(f"\n  ✓ Done in {elapsed:.0f}s")
    return elapsed


def main():
    start = datetime.now(timezone.utc)
    print(f"\nFBT Pipeline — {start.strftime('%Y-%m-%d %H:%M UTC')}")
    print(f"Data dir: {os.environ.get('FBT_DATA_DIR', os.path.expanduser('~/.fbt_data'))}")

    print("\n--- Refreshing Shopify token ---")
    refresh_shopify_token()

    timings = {}

    timings["product_metadata"] = step("1/8  Product Metadata", "product_metadata.py")
    timings["weekly_delta"]     = step("2/8  Weekly Delta",     "weekly_delta.py")
    timings["cf_pipeline"]      = step("3/8  Collaborative Filtering", "cf_pipeline.py")
    timings["add_final_score"]  = step("4/8  Final Score Calculation", "add_final_score.py")
    timings["bestsellers"]      = step("5/8  Top Bestsellers",  "bestsellers.py")
    timings["fix_names"]        = step("6/8  Fix Product Names", "fix_names.py")
    timings["format_sheets"]    = step("7/8  Format All Sheets", "format_all_sheets.py")

    total = sum(timings.values())
    print(f"\n{'='*60}")
    print(f"  Pipeline complete in {total/60:.1f} min")
    print(f"{'='*60}")
    for name, t in timings.items():
        print(f"  {name:<25} {t:>6.0f}s")


if __name__ == "__main__":
    main()
