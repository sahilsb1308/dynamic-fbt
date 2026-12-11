"""
Fetches product metadata from Shopify — title, category, price, inventory.
Stores in Google Sheet 'Product Metadata' and local CSV cache.
Run once after initial setup, then weekly alongside delta script.
"""
import requests
import csv
import time
from config import API_BASE, SHOPIFY_HEADERS, PRODUCTS_CSV, SHEET_PRODUCTS
from sheets_helper import get_service, overwrite_sheet

def fetch_all_products():
    products = {}
    url = f"{API_BASE}/products.json"
    params = {"limit": 250, "fields": "id,title,product_type,tags,variants,status"}
    page = 0

    while url:
        resp = requests.get(url, headers=SHOPIFY_HEADERS, params=params if page == 0 else None)
        if resp.status_code == 429:
            time.sleep(2)
            continue
        if resp.status_code != 200:
            print(f"Error {resp.status_code}: {resp.text[:200]}")
            break

        for p in resp.json().get("products", []):
            pid = str(p["id"])
            variants = p.get("variants", [])
            prices = [float(v["price"]) for v in variants if v.get("price")]
            inventory = sum(v.get("inventory_quantity", 0) for v in variants)
            avg_price = round(sum(prices) / len(prices), 2) if prices else 0.0

            products[pid] = {
                "product_id": pid,
                "title": p.get("title", ""),
                "product_type": p.get("product_type", ""),
                "tags": p.get("tags", ""),
                "avg_price": avg_price,
                "inventory_total": inventory,
                "status": p.get("status", "active"),
            }

        page += 1
        link = resp.headers.get("Link", "")
        url = None
        params = None
        for part in link.split(","):
            if 'rel="next"' in part:
                url = part.split(";")[0].strip().strip("<>")
                break

        if page % 10 == 0:
            print(f"  Fetched {len(products)} products...")

    return products

def save_products_csv(products):
    with open(PRODUCTS_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "product_id", "title", "product_type", "tags",
            "avg_price", "inventory_total", "status"
        ])
        writer.writeheader()
        for p in products.values():
            writer.writerow(p)
    print(f"Saved {len(products)} products to CSV.")

def push_to_sheet(products):
    service = get_service()
    rows = [["product_id", "title", "product_type", "tags", "avg_price", "inventory_total", "status"]]
    for p in products.values():
        rows.append([
            p["product_id"], p["title"], p["product_type"], p["tags"],
            p["avg_price"], p["inventory_total"], p["status"]
        ])
    overwrite_sheet(service, SHEET_PRODUCTS, rows)

def load_products_from_csv():
    products = {}
    try:
        with open(PRODUCTS_CSV, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                products[row["product_id"]] = row
    except FileNotFoundError:
        pass
    return products

if __name__ == "__main__":
    print("Fetching product metadata from Shopify...")
    products = fetch_all_products()
    print(f"Total products: {len(products)}")
    save_products_csv(products)
    print("Pushing to Google Sheet...")
    push_to_sheet(products)
    print("Done.")
