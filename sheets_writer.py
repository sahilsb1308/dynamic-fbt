import json
import csv
import time
from google.oauth2 import service_account
from googleapiclient.discovery import build

SHEET_ID = "1hfM7PkQVoWc7orCcYjtA7Qar9nPOF3N59Jp4ziirpyw"
SERVICE_ACCOUNT_FILE = "/Users/sahil/Documents/Dynamic FBT/product-master-502007-8819582162a6.json"
COOCCURRENCE_CSV = "/private/tmp/claude-502/-Users-sahil-Documents-Dynamic-FBT/e93ec8ff-5998-4012-b73b-d22a00a0d58f/scratchpad/cooccurrence_table.csv"
WEEKLY_CSV = "/private/tmp/claude-502/-Users-sahil-Documents-Dynamic-FBT/e93ec8ff-5998-4012-b73b-d22a00a0d58f/scratchpad/weekly_snapshots.csv"

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

def get_service():
    creds = service_account.Credentials.from_service_account_file(
        SERVICE_ACCOUNT_FILE, scopes=SCOPES
    )
    return build("sheets", "v4", credentials=creds)

def clear_and_write(service, sheet_name, rows):
    sheets = service.spreadsheets()

    # Ensure sheet exists
    meta = sheets.get(spreadsheetId=SHEET_ID).execute()
    existing = [s["properties"]["title"] for s in meta["sheets"]]

    if sheet_name not in existing:
        sheets.batchUpdate(
            spreadsheetId=SHEET_ID,
            body={"requests": [{"addSheet": {"properties": {"title": sheet_name}}}]}
        ).execute()
        print(f"Created sheet: {sheet_name}")

    # Clear existing
    sheets.values().clear(
        spreadsheetId=SHEET_ID,
        range=f"{sheet_name}!A1:Z100000"
    ).execute()

    # Write in batches of 1000 rows
    batch_size = 1000
    total = len(rows)
    for i in range(0, total, batch_size):
        batch = rows[i:i+batch_size]
        sheets.values().update(
            spreadsheetId=SHEET_ID,
            range=f"{sheet_name}!A{i+1}",
            valueInputOption="RAW",
            body={"values": batch}
        ).execute()
        print(f"  Written {min(i+batch_size, total)}/{total} rows...")
        time.sleep(0.3)

def write_cooccurrence_sheet(service):
    rows = []
    rows.append(["product_id_a", "product_name_a", "product_id_b", "product_name_b", "raw_count", "normalized_score"])
    with open(COOCCURRENCE_CSV, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append([
                row["product_id_a"],
                row["product_name_a"],
                row["product_id_b"],
                row["product_name_b"],
                float(row["raw_cooccurrence"]),
                float(row["normalized_score"]),
            ])
    print(f"\nWriting {len(rows)-1} pairs to 'Co-occurrence Table' sheet...")
    clear_and_write(service, "Co-occurrence Table", rows)
    print("Done.")

def write_weekly_sheet(service):
    import os
    if not os.path.exists(WEEKLY_CSV):
        print("No weekly snapshot file found — skipping.")
        return
    rows = []
    rows.append(["week_start", "product_id_a", "product_id_b", "pair_count"])
    with open(WEEKLY_CSV, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append([row["week_start"], row["product_id_a"], row["product_id_b"], float(row["pair_count"])])
    print(f"\nWriting {len(rows)-1} rows to 'Weekly Snapshots' sheet...")
    clear_and_write(service, "Weekly Snapshots", rows)
    print("Done.")

if __name__ == "__main__":
    print("Connecting to Google Sheets...")
    service = get_service()
    write_cooccurrence_sheet(service)
    write_weekly_sheet(service)
    print("\nAll done. Check your sheet:")
    print(f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit")
