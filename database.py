# sqlite3 lets python open the database and run sql
import sqlite3
# path puts bank.db next to this file even if we start python elsewhere
from pathlib import Path

DATABASE_PATH = Path(__file__).with_name("bank.db")


def get_connection():
    # each request gets its own connection to the same file
    conn = sqlite3.connect(DATABASE_PATH)
    # named columns let us read a row with keys like balance
    conn.row_factory = sqlite3.Row
    # sqlite needs this setting on each connection to check foreign keys
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize_database():
    # opening the connection creates the file if it is missing
    conn = get_connection()
    try:
        # these statements let us restart the app without replacing saved tables
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                balance INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY,
                account_id INTEGER NOT NULL REFERENCES accounts(id),
                type TEXT NOT NULL CHECK (type IN ('deposit', 'withdrawal')),
                amount INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        """)
    finally:
        # always release the connection even if setup fails
        conn.close()
