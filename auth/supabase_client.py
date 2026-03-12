"""
auth/supabase_client.py
───────────────────────
Singleton Supabase client initialised from .env variables.
"""

import os
from dotenv import load_dotenv
from supabase import create_client, Client

# Load .env from project root
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY: str = os.getenv("SUPABASE_KEY", "")

_client: Client | None = None


def get_supabase() -> Client:
    """Return a cached Supabase client (created once)."""
    global _client
    if _client is None:
        if not SUPABASE_URL or not SUPABASE_KEY:
            raise RuntimeError(
                "SUPABASE_URL and SUPABASE_KEY must be set in .env file.\n"
                "Create a .env file in the project root with:\n"
                "  SUPABASE_URL=https://xxxx.supabase.co\n"
                "  SUPABASE_KEY=eyJhbG..."
            )
        _client = create_client(SUPABASE_URL, SUPABASE_KEY)
    return _client
