import os
from dotenv import load_dotenv
from pymongo import MongoClient, ASCENDING, DESCENDING

load_dotenv()

MONGO_URL = os.getenv("MONGO_URL")

if not MONGO_URL:
    raise RuntimeError("MONGO_URL is not configured")

client = MongoClient(MONGO_URL, serverSelectionTimeoutMS=5000)

db = client["url_db"]

# Stores shortened URLs and their aggregate click counts.
collection = db["urls"]

# Stores an individual record for every successful redirect.
click_events = db["click_events"]

collection.create_index(
    [("short_code", 1)],
    unique=True,
    name="unique_short_code"
)

click_events.create_index(
    [("short_code", 1), ("clicked_at", DESCENDING)],
    name="short_code_clicked_at"
)

users = db["users"]

users.create_index(
    [("email", 1)],
    unique=True,
    name="unique_user_email"
)

collection.create_index(
    [("dedup_key", ASCENDING)],
    unique=True,
    partialFilterExpression={"dedup_key": {"$type": "string"}},
    name="unique_owner_dedup_key",
)
