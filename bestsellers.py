"""
Pulls 365 days of orders, sums revenue per product (price × quantity),
ranks top 10 by total revenue and pushes to 'Top Bestsellers' sheet tab.
"""
import requests
import time
import threading
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from config import API_BASE, SHOPIFY_HEADERS, ROLLING_DAYS, SHEET_ID
from sheets_helper import get_service, overwrite_sheet

SHEET_BESTSELLERS = "Top Bestsellers"

now = datetime.now(timezone.utc)
lock = threading.Lock()
product_revenue = defaultdict(float)
product_units = defaultdict(int)
product_names = {}


def fetch_week(week_start, week_end):
    orders = []
    url = f"{API_BASE}/orders.json"
    params = {
        "status": "any",
        "limit": 250,
        "created_at_min": week_start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "created_at_max": week_end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fields": "id,line_items"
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
                    time.sleep(wait)
                    continue
                if resp.status_code != 200:
                    return week_start, orders
                break
            except Exception as e:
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


def process(orders):
    local_rev = defaultdict(float)
    local_units = defaultdict(int)
    local_names = {}
    for order in orders:
        for item in order.get("line_items", []):
            pid = item.get("product_id")
            if not pid or not item.get("product_exists", True):
                continue
            pid = str(pid)
            qty = item.get("quantity", 1)
            price = float(item.get("price", 0))
            local_rev[pid] += price * qty
            local_units[pid] += qty
            if pid not in local_names:
                local_names[pid] = item.get("title", "")
    with lock:
        for pid, rev in local_rev.items():
            product_revenue[pid] += rev
        for pid, units in local_units.items():
            product_units[pid] += units
        for pid, name in local_names.items():
            if pid not in product_names:
                product_names[pid] = name


def build_chunks():
    chunks, cursor = [], now - timedelta(days=ROLLING_DAYS)
    while cursor < now:
        end = min(cursor + timedelta(days=7), now)
        chunks.append((cursor, end))
        cursor = end
    return chunks


if __name__ == "__main__":
    chunks = build_chunks()
    print(f"Fetching revenue data — {len(chunks)} weeks, 10 workers\n", flush=True)

    completed = 0
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(fetch_week, s, e): (s, e) for s, e in chunks}
        for future in as_completed(futures):
            week_start, orders = future.result()
            process(orders)
            completed += 1
            print(f"  [{completed}/{len(chunks)}] {week_start.strftime('%Y-%m-%d')} "
                  f"— {len(orders):,} orders | {len(product_revenue):,} products tracked", flush=True)

    # Rank by revenue
    ranked = sorted(product_revenue.items(), key=lambda x: -x[1])
    top10 = ranked[:10]

    total_revenue = sum(product_revenue.values())

    print(f"\nTop 10 Bestsellers by Revenue (last 365 days):")
    print(f"{'Rank':<5} {'Product':<45} {'Revenue':>12} {'Units':>8} {'% of Total':>10}")
    print("-" * 85)
    for i, (pid, rev) in enumerate(top10, 1):
        name = product_names.get(pid, pid)
        units = product_units[pid]
        pct = (rev / total_revenue * 100) if total_revenue else 0
        print(f"  {i:<4} {name[:44]:<44} ₹{rev:>11,.0f} {units:>8,} {pct:>9.1f}%")

    # Push to sheet
    service = get_service()
    sheet_rows = [
        ["rank", "product_id", "product_name", "total_revenue_inr",
         "units_sold", "revenue_share_pct"]
    ]
    for i, (pid, rev) in enumerate(top10, 1):
        name = product_names.get(pid, pid)
        units = product_units[pid]
        pct = round(rev / total_revenue * 100, 2) if total_revenue else 0
        sheet_rows.append([i, pid, name, round(rev, 2), units, pct])

    overwrite_sheet(service, SHEET_BESTSELLERS, sheet_rows)
    print(f"\nPushed to sheet tab: '{SHEET_BESTSELLERS}'")
