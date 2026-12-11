"""
Formats all sheet tabs with consistent styling:
- Dark header, frozen row, bold white text
- Column-specific accent colors
- Auto-resize columns
- Center-align numeric columns
"""
from config import SHEET_ID
from sheets_helper import get_service


def hex_to_rgb(hex_color):
    h = hex_color.lstrip("#")
    return {
        "red": int(h[0:2], 16) / 255,
        "green": int(h[2:4], 16) / 255,
        "blue": int(h[4:6], 16) / 255,
    }


HEADER_BG = "1a1a2e"
WHITE = {"red": 1, "green": 1, "blue": 1}

SHEETS = {
    # sheet_id: (title, num_cols, num_data_rows, accent_col_index, accent_hex, numeric_start_col)
    27771866:  ("Co-occurrence Table", 10, 34192, 9, "1b5e20", 4),
    1147437531: ("Weekly Snapshots",   4, 364346, 3, "0d47a1", 3),
    1871138568: ("Product Metadata",   7, 717,    4, "e65100", 4),
}

# Extra tabs looked up by name (sheet_id resolved at runtime)
EXTRA_SHEETS_BY_NAME = {
    # name: (num_cols, num_data_rows, accent_col_index, accent_hex, numeric_start_col)
    "Top Bestsellers": (6, 10, 3, "b71c1c", 3),
}


def header_requests(sheet_id, num_cols, accent_col, accent_hex, num_data_rows, numeric_start):
    return [
        # Freeze header
        {
            "updateSheetProperties": {
                "properties": {
                    "sheetId": sheet_id,
                    "gridProperties": {"frozenRowCount": 1}
                },
                "fields": "gridProperties.frozenRowCount"
            }
        },
        # Dark header background + bold white
        {
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1,
                    "startColumnIndex": 0, "endColumnIndex": num_cols
                },
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": hex_to_rgb(HEADER_BG),
                        "textFormat": {
                            "bold": True,
                            "foregroundColor": WHITE,
                            "fontSize": 10,
                        },
                        "horizontalAlignment": "CENTER",
                        "verticalAlignment": "MIDDLE",
                    }
                },
                "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment,verticalAlignment)"
            }
        },
        # Accent color on key column header
        {
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1,
                    "startColumnIndex": accent_col, "endColumnIndex": accent_col + 1
                },
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": hex_to_rgb(accent_hex),
                        "textFormat": {
                            "bold": True,
                            "foregroundColor": WHITE,
                            "fontSize": 10,
                        },
                        "horizontalAlignment": "CENTER",
                    }
                },
                "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment)"
            }
        },
        # Light accent tint on key column data
        {
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": num_data_rows + 1,
                    "startColumnIndex": accent_col, "endColumnIndex": accent_col + 1
                },
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": hex_to_rgb("f9fbe7"),
                        "textFormat": {"bold": True},
                        "horizontalAlignment": "CENTER",
                    }
                },
                "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment)"
            }
        },
        # Center-align all numeric columns
        {
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": num_data_rows + 1,
                    "startColumnIndex": numeric_start, "endColumnIndex": num_cols
                },
                "cell": {
                    "userEnteredFormat": {
                        "horizontalAlignment": "CENTER",
                    }
                },
                "fields": "userEnteredFormat.horizontalAlignment"
            }
        },
        # Header row height
        {
            "updateDimensionProperties": {
                "range": {
                    "sheetId": sheet_id, "dimension": "ROWS",
                    "startIndex": 0, "endIndex": 1
                },
                "properties": {"pixelSize": 36},
                "fields": "pixelSize"
            }
        },
        # Bottom border on header
        {
            "updateBorders": {
                "range": {
                    "sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1,
                    "startColumnIndex": 0, "endColumnIndex": num_cols
                },
                "bottom": {
                    "style": "SOLID_MEDIUM",
                    "color": hex_to_rgb(accent_hex),
                }
            }
        },
        # Auto-resize columns
        {
            "autoResizeDimensions": {
                "dimensions": {
                    "sheetId": sheet_id, "dimension": "COLUMNS",
                    "startIndex": 0, "endIndex": num_cols
                }
            }
        },
    ]


def run():
    service = get_service()

    # Resolve extra tabs by name
    meta = service.spreadsheets().get(spreadsheetId=SHEET_ID).execute()
    name_to_id = {s["properties"]["title"]: s["properties"]["sheetId"] for s in meta["sheets"]}

    all_requests = []

    for sheet_id, (title, num_cols, num_rows, accent_col, accent_hex, numeric_start) in SHEETS.items():
        print(f"  Queuing: {title}")
        all_requests.extend(
            header_requests(sheet_id, num_cols, accent_col, accent_hex, num_rows, numeric_start)
        )

    for name, (num_cols, num_rows, accent_col, accent_hex, numeric_start) in EXTRA_SHEETS_BY_NAME.items():
        if name in name_to_id:
            print(f"  Queuing: {name}")
            all_requests.extend(
                header_requests(name_to_id[name], num_cols, accent_col, accent_hex, num_rows, numeric_start)
            )
        else:
            print(f"  Skipping: {name} (tab not found yet)")

    print(f"Sending {len(all_requests)} formatting requests...", flush=True)
    service.spreadsheets().batchUpdate(
        spreadsheetId=SHEET_ID,
        body={"requests": all_requests}
    ).execute()
    print("All tabs formatted.")


if __name__ == "__main__":
    run()
