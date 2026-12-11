"""
Collaborative Filtering pipeline.
Fetches 365 days of orders with customer_id, builds a customer→products map,
then computes CF score per pair = unique customers who bought both products.

Saves cf_scores.csv: product_id_a, product_id_b, shared_customers, cf_score (0-1)
"""
import requests
import csv
import time
import threading
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from config import (
    API_BASE, SHOPIFY_HEADERS, CF_CSV, ROLLING_DAYS, MIN_COOCCURRENCE
)

now = datetime.now(timezone.utc)
lock = threading.Lock()

# customer_id -> set of product_ids (across all orders)
customer_products = defaultdict(set)
total_orders = 0
guest_orders = 0


def fetch_week(week_start, week_end):
    orders = []
    url = f"{API_BASE}/orders.json"
    params = {
        "status": "any",
        "limit": 250,
        "created_at_min": week_start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "created_at_max": week_end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fields": "id,customer,line_items"
    }
    while url:
        for attempt in range(5):
            try:
                resp = requests.get(
                    url, headers=SHOPIFY_HEADERS,
                    params=params if not orders else None, timeout=30
                )
                if resp.status_code == 429:
                    wait = int(resp.headers.get("Retry-After", 8))
                    print(f"    Rate limited — waiting {wait}s...", flush=True)
                    time.sleep(wait)
                    continue
                if resp.status_code != 200:
                    print(f"    HTTP {resp.status_code} for {week_start.date()}", flush=True)
                    return week_start, orders
                break
            except Exception as e:
                print(f"    Error: {e}", flush=True)
                time.sleep(5)

        batch = resp.json().get("orders", [])
        orders.extend(batch)
        time.sleep(0.3)

        link = resp.headers.get("Link", "")
        url = None
        params = None
        for part in link.split(","):
            if 'rel="next"' in part:
                url = part.split(";")[0].strip().strip("<>")
                break

    return week_start, orders


def process_orders(orders):
    global total_orders, guest_orders
    local_map = defaultdict(set)
    local_guests = 0

    for order in orders:
        customer = order.get("customer")
        if not customer or not customer.get("id"):
            local_guests += 1
            continue  # skip guest checkouts — no stable identity

        cid = str(customer["id"])
        for item in order.get("line_items", []):
            pid = item.get("product_id")
            if pid and item.get("product_exists", True):
                local_map[cid].add(str(pid))

    with lock:
        for cid, products in local_map.items():
            customer_products[cid].update(products)
        total_orders += len(orders)
        guest_orders += local_guests


def build_chunks():
    chunks, cursor = [], now - timedelta(days=ROLLING_DAYS)
    while cursor < now:
        end = min(cursor + timedelta(days=7), now)
        chunks.append((cursor, end))
        cursor = end
    return chunks


def compute_cf_scores():
    """Count unique customers who bought each product pair."""
    from itertools import combinations
    pair_customers = defaultdict(int)

    print(f"\nBuilding CF pairs from {len(customer_products):,} customers...", flush=True)
    for cid, products in customer_products.items():
        if len(products) < 2:
            continue
        for a, b in combinations(sorted(products), 2):
            key = (a, b)  # already sorted
            pair_customers[key] += 1

    # Filter to pairs with at least 2 shared customers
    filtered = {k: v for k, v in pair_customers.items() if v >= MIN_COOCCURRENCE}
    print(f"  {len(filtered):,} pairs with 2+ shared customers", flush=True)

    if not filtered:
        return {}

    max_v = max(filtered.values())
    return {k: round(v / max_v, 4) for k, v in filtered.items()}


if __name__ == "__main__":
    chunks = build_chunks()
    print(f"CF Pipeline — {len(chunks)} weekly chunks, 10 workers\n", flush=True)

    completed = 0
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(fetch_week, s, e): (s, e) for s, e in chunks}
        for future in as_completed(futures):
            week_start, orders = future.result()
            process_orders(orders)
            completed += 1
            print(
                f"  [{completed}/{len(chunks)}] {week_start.strftime('%Y-%m-%d')} "
                f"— {len(orders):,} orders | customers so far: {len(customer_products):,}",
                flush=True
            )

    print(f"\nTotal: {total_orders:,} orders | {guest_orders:,} guest (skipped) | "
          f"{len(customer_products):,} identified customers", flush=True)

    cf_scores = compute_cf_scores()

    with open(CF_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["product_id_a", "product_id_b", "shared_customers", "cf_score"])
        # Write raw counts too for reference
        from itertools import combinations
        pair_customers = defaultdict(int)
        for cid, products in customer_products.items():
            if len(products) < 2:
                for a, b in combinations(sorted(products), 2):
                    pair_customers[(a, b)] += 1
        for key, norm in sorted(cf_scores.items(), key=lambda x: -x[1]):
            writer.writerow([key[0], key[1], pair_customers.get(key, 0), norm])

    print(f"\nSaved: {CF_CSV}")
    print(f"Top 10 CF pairs:")
    top = sorted(cf_scores.items(), key=lambda x: -x[1])[:10]
    for key, score in top:
        print(f"  {key[0]} + {key[1]} → {score}")
