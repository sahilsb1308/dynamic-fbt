import time
from google.oauth2 import service_account
from googleapiclient.discovery import build
from config import SHEET_ID, SERVICE_ACCOUNT_FILE, SCOPES

def get_service():
    creds = service_account.Credentials.from_service_account_file(
        SERVICE_ACCOUNT_FILE, scopes=SCOPES
    )
    return build("sheets", "v4", credentials=creds)

def ensure_sheet(service, name, row_count=100000):
    meta = service.spreadsheets().get(spreadsheetId=SHEET_ID).execute()
    existing = {s["properties"]["title"]: s["properties"]["sheetId"] for s in meta["sheets"]}
    if name not in existing:
        service.spreadsheets().batchUpdate(
            spreadsheetId=SHEET_ID,
            body={"requests": [{"addSheet": {"properties": {"title": name, "gridProperties": {"rowCount": row_count, "columnCount": 26}}}}]}
        ).execute()
        print(f"  Created sheet tab: {name} ({row_count} rows)")
    else:
        # Expand rows if needed
        sheet_id = existing[name]
        service.spreadsheets().batchUpdate(
            spreadsheetId=SHEET_ID,
            body={"requests": [{"updateSheetProperties": {"properties": {"sheetId": sheet_id, "gridProperties": {"rowCount": row_count}}, "fields": "gridProperties.rowCount"}}]}
        ).execute()

def clear_sheet(service, name):
    service.spreadsheets().values().clear(
        spreadsheetId=SHEET_ID,
        range=f"'{name}'!A1:Z500000"
    ).execute()

def write_rows(service, sheet_name, rows, start_row=1):
    batch_size = 2000
    total = len(rows)
    for i in range(0, total, batch_size):
        batch = rows[i:i+batch_size]
        service.spreadsheets().values().update(
            spreadsheetId=SHEET_ID,
            range=f"'{sheet_name}'!A{start_row + i}",
            valueInputOption="RAW",
            body={"values": batch}
        ).execute()
        if total > batch_size:
            print(f"  {min(i+batch_size, total)}/{total} rows written...")
        time.sleep(0.2)

def read_sheet(service, sheet_name):
    result = service.spreadsheets().values().get(
        spreadsheetId=SHEET_ID,
        range=f"'{sheet_name}'!A1:Z500000"
    ).execute()
    return result.get("values", [])

def overwrite_sheet(service, sheet_name, rows):
    ensure_sheet(service, sheet_name)
    clear_sheet(service, sheet_name)
    write_rows(service, sheet_name, rows)
    print(f"  Sheet '{sheet_name}' updated with {len(rows)-1} data rows.")
