"""
Corrects stale product names in the Co-occurrence Table.
Shopify stores line_item titles at order time, so names drift as products get renamed.
This overwrites columns B and D using Product Metadata as ground truth.
"""
import sys
from sheets_helper import get_service, read_sheet
from config import SHEET_ID, SHEET_COOCCURRENCE, SHEET_PRODUCTS
from googleapiclient.discovery import build
from google.oauth2.service_account import Credentials
from config import SERVICE_ACCOUNT_FILE, SCOPES


def run():
    creds = Credentials.from_service_account_file(SERVICE_ACCOUNT_FILE, scopes=SCOPES)
    svc = build("sheets", "v4", credentials=creds)
    shared = get_service()

    print("Reading Product Metadata...")
    meta_rows = read_sheet(shared, SHEET_PRODUCTS)
    id_to_name = {}
    for r in meta_rows[1:]:
        if r and len(r) >= 2:
            id_to_name[str(r[0]).strip()] = str(r[1]).strip()
    print(f"  {len(id_to_name)} products loaded")

    print("Reading Co-occurrence Table...")
    coocc_rows = read_sheet(shared, SHEET_COOCCURRENCE)
    data = coocc_rows[1:]
    print(f"  {len(data)} rows")

    name_a_values = []
    name_b_values = []
    fixes = 0
    for row in data:
        if len(row) < 4:
            name_a_values.append([""])
            name_b_values.append([""])
            continue
        pid_a, name_a, pid_b, name_b = row[0], row[1], row[2], row[3]
        correct_a = id_to_name.get(pid_a, name_a)
        correct_b = id_to_name.get(pid_b, name_b)
        if name_a != correct_a or name_b != correct_b:
            fixes += 1
        name_a_values.append([correct_a])
        name_b_values.append([correct_b])

    if fixes == 0:
        print("  All names already correct, nothing to update.")
        return

    print(f"  {fixes} rows with stale names — writing corrections...")
    n = len(data)
    svc.spreadsheets().values().batchUpdate(
        spreadsheetId=SHEET_ID,
        body={
            "valueInputOption": "RAW",
            "data": [
                {"range": f"{SHEET_COOCCURRENCE}!B2:B{n+1}", "values": name_a_values},
                {"range": f"{SHEET_COOCCURRENCE}!D2:D{n+1}", "values": name_b_values},
            ]
        }
    ).execute()
    print(f"  Done. Fixed {fixes} rows.")


if __name__ == "__main__":
    run()
