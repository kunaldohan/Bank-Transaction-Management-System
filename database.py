# sqlite3 lets python open the database and run sql
import sqlite3
# path puts bank.db next to this file even if we start python elsewhere
from pathlib import Path
# token_bytes makes a fresh random nonce for each encrypted name
from secrets import token_bytes
# aesgcm encrypts names and invalidtag reports failed verification
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

DATABASE_PATH = Path(__file__).with_name("bank.db")
KEY_PATH = Path(__file__).with_name("bankflow.key")
name_cipher = None


def encrypt_name(name):
    # save the nonce with the ciphertext so we can decrypt the name later
    nonce = token_bytes(12)
    return nonce + name_cipher.encrypt(nonce, name.encode("utf-8"), None)


def decrypt_name(stored_name):
    # the first twelve bytes are the nonce and the rest is authenticated ciphertext
    return name_cipher.decrypt(stored_name[:12], stored_name[12:], None).decode("utf-8")


def get_connection():
    # each request gets its own connection to the same file
    conn = sqlite3.connect(DATABASE_PATH)
    # named columns let us read a row with keys like balance
    conn.row_factory = sqlite3.Row
    # sqlite needs this setting on each connection to check foreign keys
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize_database():
    global name_cipher
    # load the same private key on each restart before touching the database
    try:
        key = KEY_PATH.read_bytes()
    except FileNotFoundError:
        raise RuntimeError("Missing bankflow.key. Follow the README key setup.") from None
    if len(key) != 32:
        raise RuntimeError("bankflow.key must contain exactly 32 bytes.")
    name_cipher = AESGCM(key)

    # opening the connection creates the file if it is missing
    conn = get_connection()
    try:
        # these statements let us restart the app without replacing saved tables
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY,
                name BLOB NOT NULL,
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
        # update any names from the original app in one transaction
        # secure_delete clears old record content from database pages
        conn.execute("PRAGMA secure_delete = ON")
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute("PRAGMA user_version").fetchone()[0] == 0:
                accounts = conn.execute("SELECT id, name FROM accounts").fetchall()
                for account in accounts:
                    encrypted = encrypt_name(account["name"])
                    conn.execute("UPDATE accounts SET name = ? WHERE id = ?", (encrypted, account["id"]))
                conn.execute("PRAGMA user_version = 1")
            else:
                # check an existing name so a wrong key stops startup before new writes
                account = conn.execute("SELECT name FROM accounts LIMIT 1").fetchone()
                if account is not None:
                    decrypt_name(account["name"])
    except InvalidTag:
        raise RuntimeError("Cannot decrypt account names with the current bankflow.key.") from None
    finally:
        # always release the connection even if setup fails
        conn.close()
