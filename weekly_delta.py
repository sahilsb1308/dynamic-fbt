"""
Weekly delta script — runs every Sunday.
1. Fetch new 7 days of orders → add pairs to co-occurrence table
2. Fetch orders from 365-372 days ago → subtract those pairs
3. Recalculate normalized scores
4. Update both Google Sheet tabs
"""
import requests
import csv
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from itertools import combinations
from config import (
    API_BASE, SHOPIFY_HEADERS, COOCCURRENCE_CSV, WEEKLY_CSV,
    RECENCY_DAYS, RECENCY_MULTIPLIER, MIN_COOCCURRENCE,
    SHEET_COOCCURRENCE, SHEET_WEEKLY, TOKEN_GENERATE_URL, TOKEN_GENERATE_KEY
)
import config
from sheets_helper import get_service, overwrite_sheet, read_sheet

def refresh_token():
    resp = requests.post(
        TOKEN_GENERATE_URL,
        headers={"Authorization": TOKEN_GENERATE_KEY, "Content-Type": "application/json"},
        json={"scopes": ["read_all_orders", "read_products", "read_inventory", "read_orders"]}
    )
    token = resp.json()["data"]["token"]
    import config
    config.SHOPIFY_HEADERS["X-Shopify-Access-Token"] = token
    return token

def fetch_orders_in_range(start_dt, end_dt):
    orders = []
    url = f"{API_BASE}/orders.json"
    params = {
        "status": "any",
        "limit": 250,
        "created_at_min": start_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "created_at_max": end_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fields": "id,created_at,line_items"
    }
    page = 0
    while url:
        for attempt in range(6):
            try:
                resp = requests.get(
                    url, headers=SHOPIFY_HEADERS,
                    params=params if page == 0 else None, timeout=30
                )
            except Exception as e:
                print(f"    Request error (attempt {attempt+1}): {e}")
                time.sleep(5 * (attempt + 1))
                continue

            if resp.status_code == 429:
                wait = int(resp.headers.get("Retry-After", 10))
                print(f"    Rate limited — sleeping {wait}s...")
                time.sleep(wait)
                continue

            if resp.status_code != 200:
                print(f"    HTTP {resp.status_code} — retrying in {5*(attempt+1)}s. Body: {resp.text[:200]}")
                time.sleep(5 * (attempt + 1))
                continue

            if not resp.text.strip():
                print(f"    Empty response (attempt {attempt+1}) — retrying in 10s...")
                time.sleep(10)
                continue

            break
        else:
            print(f"    Giving up after 6 attempts for {start_dt.date()}–{end_dt.date()}")
            return orders

        data = resp.json().get("orders", [])
        orders.extend(data)
        page += 1
        link = resp.headers.get("Link", "")
        url = None
        params = None
        for part in link.split(","):
            if 'rel="next"' in part:
                url = part.split(";")[0].strip().strip("<>")
                break
        time.sleep(0.5)  # stay under Shopify rate limit between pages
    return orders

def extract_pairs(orders, now):
    recency_cutoff = now - timedelta(days=RECENCY_DAYS)
    pair_counts = defaultdict(float)
    for order in orders:
        created_raw = order.get("created_at", "")
        try:
            created_at = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
        except:
            created_at = now
        mult = RECENCY_MULTIPLIER if created_at >= recency_cutoff else 1.0
        items = order.get("line_items", [])
        products = list({str(i["product_id"]): i for i in items if i.get("product_id") and i.get("product_exists", True)}.values())
        for a, b in combinations(products, 2):
            key = tuple(sorted([str(a["product_id"]), str(b["product_id"])]))
            pair_counts[key] += mult
    return pair_counts

def load_cooccurrence_from_sheet(service):
    rows = read_sheet(service, SHEET_COOCCURRENCE)
    if not rows:
        return {}, {}
    headers = rows[0]
    pairs = {}
    names = {}
    for row in rows[1:]:
        if len(row) < 6:
            continue
        key = (row[0], row[2])
        pairs[key] = float(row[4])
        names[key] = (row[1], row[3])
    return pairs, names

def load_weekly_from_sheet(service):
    rows = read_sheet(service, SHEET_WEEKLY)
    if not rows:
        return []
    return rows[1:]

def normalize(pair_counts):
    if not pair_counts:
        return {}
    max_v = max(pair_counts.values())
    return {k: round(v / max_v, 4) for k, v in pair_counts.items()} if max_v > 0 else {}

def run_delta():
    now = datetime.now(timezone.utc)
    week_start = now - timedelta(days=7)
    expire_start = now - timedelta(days=372)
    expire_end = now - timedelta(days=365)

    print(f"Refreshing token...")
    refresh_token()

    print(f"Fetching NEW orders: {week_start.date()} → {now.date()}")
    new_orders = fetch_orders_in_range(week_start, now)
    print(f"  {len(new_orders)} new orders")

    print(f"Fetching EXPIRING orders: {expire_start.date()} → {expire_end.date()}")
    old_orders = fetch_orders_in_range(expire_start, expire_end)
    print(f"  {len(old_orders)} expiring orders")

    new_pairs = extract_pairs(new_orders, now)
    old_pairs = extract_pairs(old_orders, now)

    print("Loading current co-occurrence table from sheet...")
    service = get_service()
    current_pairs, names = load_cooccurrence_from_sheet(service)

    print("Applying delta...")
    for key, count in new_pairs.items():
        current_pairs[key] = current_pairs.get(key, 0) + count
        if key not in names:
            names[key] = (key[0], key[1])

    for key, count in old_pairs.items():
        if key in current_pairs:
            current_pairs[key] = max(0, current_pairs[key] - count)

    current_pairs = {k: v for k, v in current_pairs.items() if v >= MIN_COOCCURRENCE}

    normalized = normalize(current_pairs)

    # Save weekly snapshot
    week_label = week_start.strftime("%Y-%m-%d")
    weekly_rows = load_weekly_from_sheet(service)
    for key, count in new_pairs.items():
        weekly_rows.append([week_label, key[0], key[1], round(count, 2)])

    cutoff_label = expire_start.strftime("%Y-%m-%d")
    weekly_rows = [r for r in weekly_rows if len(r) >= 1 and r[0] >= cutoff_label]

    print("Writing updated co-occurrence table to sheet...")
    cooc_rows = [["product_id_a", "product_name_a", "product_id_b", "product_name_b", "raw_count", "normalized_score", "last_updated"]]
    for key, raw in sorted(current_pairs.items(), key=lambda x: -x[1]):
        name_a, name_b = names.get(key, (key[0], key[1]))
        cooc_rows.append([key[0], name_a, key[1], name_b, round(raw, 2), normalized.get(key, 0), now.strftime("%Y-%m-%d")])
    overwrite_sheet(service, SHEET_COOCCURRENCE, cooc_rows)

    print("Writing weekly snapshots to sheet...")
    snap_rows = [["week_start", "product_id_a", "product_id_b", "pair_count"]] + weekly_rows
    overwrite_sheet(service, SHEET_WEEKLY, snap_rows)

    # Save local CSVs so add_final_score.py can read them without re-fetching
    with open(COOCCURRENCE_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["product_id_a", "product_name_a", "product_id_b", "product_name_b", "raw_count", "normalized_score"])
        for key, raw in sorted(current_pairs.items(), key=lambda x: -x[1]):
            name_a, name_b = names.get(key, (key[0], key[1]))
            writer.writerow([key[0], name_a, key[1], name_b, round(raw, 2), normalized.get(key, 0)])

    with open(WEEKLY_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["week_start", "product_id_a", "product_id_b", "pair_count"])
        for r in weekly_rows:
            writer.writerow(r)

    print(f"Saved local CSVs: {COOCCURRENCE_CSV}")
    print(f"\nDelta complete. {len(current_pairs)} active pairs. {len(new_pairs)} new pairs added. {len(old_pairs)} expired pairs subtracted.")

if __name__ == "__main__":
    run_delta()
