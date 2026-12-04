import os
from pathlib import Path

os.umask(0o077)

BACKEND = Path(__file__).resolve().parent
PROJECT = BACKEND.parent
STATE_DIR = Path(os.getenv("FLOW_STATE_DIR", PROJECT / ".local"))
HANDBOOK = Path(os.getenv("FLOW_HANDBOOK", PROJECT / "handbook.example.md"))
LEDGER = Path(os.getenv("FLOW_LEDGER", STATE_DIR / "published.tsv"))
AUTH_DIR = Path(os.getenv("FLOW_X_AUTH_DIR", STATE_DIR / "x-auth"))
PUBLIC_ORIGIN = os.getenv("FLOW_PUBLIC_ORIGIN", "http://127.0.0.1:8767").rstrip("/")

X_OWNER = os.getenv("FLOW_X_OWNER", "").strip().lstrip("@")
X_CLIENT_ID = os.getenv("FLOW_X_CLIENT_ID", "").strip()
ARTICLE_DIR = Path(os.getenv("FLOW_ARTICLE_DIR", STATE_DIR / "articles"))
