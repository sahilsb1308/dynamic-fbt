import os

# Load .env file for local development (python-dotenv optional)
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
except ImportError:
    pass

SHOP = "swiss-beauty-dev.myshopify.com"
SHOPIFY_TOKEN = os.environ.get("SHOPIFY_TOKEN", "")
SHOPIFY_HEADERS = {"X-Shopify-Access-Token": SHOPIFY_TOKEN}
API_BASE = f"https://{SHOP}/admin/api/2024-01"
TOKEN_GENERATE_URL = "https://backgroundprocessor.swiss-custom.site/api/public/token/generate"
TOKEN_GENERATE_KEY = os.environ["TOKEN_GENERATE_KEY"]

SHEET_ID = "1hfM7PkQVoWc7orCcYjtA7Qar9nPOF3N59Jp4ziirpyw"
SERVICE_ACCOUNT_FILE = os.environ.get(
    "GOOGLE_SERVICE_ACCOUNT_FILE",
    os.path.join(os.path.dirname(__file__), "product-master-502007-8819582162a6.json")
)
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

SHEET_COOCCURRENCE = "Co-occurrence Table"
SHEET_WEEKLY = "Weekly Snapshots"
SHEET_PRODUCTS = "Product Metadata"

ROLLING_DAYS = 365
RECENCY_DAYS = 90
RECENCY_MULTIPLIER = 2.0
MIN_COOCCURRENCE = 2
TOP_N = 3

# Scoring weights (must sum to 1.0)
WEIGHT_COOCCURRENCE = 0.30
WEIGHT_COLLAB = 0.25
WEIGHT_BEAUTY = 0.20
WEIGHT_TREND = 0.10
WEIGHT_PERSONAL = 0.15  # repeat-user purchase history signal

# Guardrails
PRICE_FLOOR = 99.0
CART_AFFINITY_BOOST = 1.5
COLD_START_THRESHOLD = 50
COLD_START_SCORE = 0.5

# Persistent data directory for intermediate CSVs
DATA_DIR = os.environ.get("FBT_DATA_DIR", os.path.expanduser("~/.fbt_data"))
os.makedirs(DATA_DIR, exist_ok=True)

COOCCURRENCE_CSV = os.path.join(DATA_DIR, "cooccurrence_table.csv")
WEEKLY_CSV = os.path.join(DATA_DIR, "weekly_snapshots.csv")
PRODUCTS_CSV = os.path.join(DATA_DIR, "product_metadata.csv")
CF_CSV = os.path.join(DATA_DIR, "cf_scores.csv")
FINAL_SCORES_CSV = os.path.join(DATA_DIR, "final_scores.csv")
