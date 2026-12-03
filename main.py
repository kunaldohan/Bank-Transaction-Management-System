# closing releases a connection when we leave a with block
from contextlib import closing
# pathlib locates the page and fileresponse sends it to the browser
from pathlib import Path as FilePath
from fastapi.responses import FileResponse
# fastapi routes requests and httpexception sends an error response
from fastapi import FastAPI, HTTPException, Path
# pydantic checks the json body before the endpoint runs
from pydantic import BaseModel, Field, field_validator
# database.py sets up sqlite and encrypts and decrypts names
from database import decrypt_name, encrypt_name, get_connection, initialize_database

app = FastAPI(title="BankFlow API", redoc_url=None)

# this is the largest integer sqlite can store
MAX_PAISE = 2**63 - 1

# fastapi calls this regular function before accepting requests
app.router.add_event_handler("startup", initialize_database)


# serve the browser page without listing it as a banking endpoint in swagger
@app.get("/", include_in_schema=False)
def home():
    return FileResponse(FilePath(__file__).with_name("index.html"), media_type="text/html")


class AccountInput(BaseModel):
    # fastapi uses this model to expect a json object with a text name
    name: str

    @field_validator("name")
    @classmethod
    def clean_name(cls, name: str) -> str:
        # trim spaces and let pydantic return 422 if nothing is left
        name = name.strip()
        if not name:
            raise ValueError("Name cannot be empty")
        return name


class MoneyInput(BaseModel):
    # strict integers reject strings and decimals even if they look like rupees
    amount: int = Field(strict=True, gt=0, le=MAX_PAISE // 100, description="Whole rupees")


def find_account(conn, account_id):
    # the question mark keeps the value separate from the sql instructions
    # execute returns a cursor and fetchone reads the first matching row
    account = conn.execute(
        "SELECT id, name, balance AS balance_paise FROM accounts WHERE id = ?",
        (account_id,),
    ).fetchone()
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")
    details = dict(account)
    # return the readable name while keeping ciphertext in sqlite
    details["name"] = decrypt_name(details["name"])
    return details


# this decorator connects post requests at /accounts to this function
@app.post("/accounts", status_code=201)
def create_account(body: AccountInput):
    # the inner with commits on success or rolls back if an error escapes
    with closing(get_connection()) as conn, conn:
        # sqlite supplies the id and the default zero balance
        cursor = conn.execute("INSERT INTO accounts (name) VALUES (?)", (encrypt_name(body.name),))
        return find_account(conn, cursor.lastrowid)


# the braces capture the id from the url and path checks its valid range
@app.get("/accounts/{account_id}")
def get_account(account_id: int = Path(gt=0, le=MAX_PAISE)):
    with closing(get_connection()) as conn:
        return find_account(conn, account_id)


def change_balance(account_id, rupees, transaction_type):
    # integer paise avoids rounding errors from floating point arithmetic
    amount_paise = rupees * 100
    with closing(get_connection()) as conn, conn:
        # reserve the write lock before reading so writers take turns
        conn.execute("BEGIN IMMEDIATE")
        account = find_account(conn, account_id)
        balance = account["balance_paise"]
        if transaction_type == "withdrawal":
            if amount_paise > balance:
                raise HTTPException(status_code=400, detail="Insufficient balance")
            new_balance = balance - amount_paise
        else:
            new_balance = balance + amount_paise
            if new_balance > MAX_PAISE:
                raise HTTPException(status_code=400, detail="Balance limit exceeded")

        # update the current balance and record the positive amount in history
        conn.execute("UPDATE accounts SET balance = ? WHERE id = ?", (new_balance, account_id))
        conn.execute(
            "INSERT INTO transactions (account_id, type, amount) VALUES (?, ?, ?)",
            (account_id, transaction_type, amount_paise),
        )
        # leaving the inner with saves both writes or undoes both on error
        account["balance_paise"] = new_balance
        return account


# post a json amount in rupees to add money to an existing account
@app.post("/accounts/{account_id}/deposit")
def deposit(body: MoneyInput, account_id: int = Path(gt=0, le=MAX_PAISE)):
    return change_balance(account_id, body.amount, "deposit")


# withdrawals use the same database steps with an extra balance check
@app.post("/accounts/{account_id}/withdraw")
def withdraw(body: MoneyInput, account_id: int = Path(gt=0, le=MAX_PAISE)):
    return change_balance(account_id, body.amount, "withdrawal")


# get the saved transactions from oldest to newest
@app.get("/accounts/{account_id}/transactions")
def get_transactions(account_id: int = Path(gt=0, le=MAX_PAISE)):
    with closing(get_connection()) as conn:
        # check the account first so a missing id returns 404
        find_account(conn, account_id)
        rows = conn.execute(
            """SELECT id, account_id, type, amount AS amount_paise, created_at
               FROM transactions WHERE account_id = ? ORDER BY id""",
            (account_id,),
        ).fetchall()
        # fastapi turns the list of dictionaries into a json array
        history = []
        for row in rows:
            history.append(dict(row))
        return history
