# BankFlow API — Bank Transaction Management System

BankFlow is a local educational project for practising backend development with fictional accounts and money. It does not implement authentication, authorization or production-grade banking security.

## Features

- Create a named account with a zero balance.
- Read an account and its current balance.
- Deposit or withdraw a positive whole number of rupees.
- View account history in the order transactions were recorded.
- Reject overdrafts, including when withdrawal requests overlap.

## Technology stack

Python runs the code. FastAPI defines the endpoints and serves Swagger UI. Pydantic checks input. Uvicorn runs the web server. Python's built-in `sqlite3` module reads and writes SQLite. Pytest runs tests using FastAPI's TestClient, which requires `httpx2`.

## System architecture

```text
Swagger UI → Uvicorn → FastAPI endpoints (main.py) → sqlite3 (database.py) → bank.db
```

The basic browser page in `index.html` calls the same five endpoints as Swagger UI.

## Application data flow

1. The client sends an HTTP request. FastAPI matches the method and path to a function.
2. FastAPI and Pydantic check the path parameters and JSON body. Invalid input returns 422 before the function runs.
3. The function opens a connection. For deposits and withdrawals, it converts rupees to paise and starts a write transaction before reading the balance.
4. The function checks the account and the banking rules, updates the balance, and adds a history row. SQLite commits both writes together. If an exception leaves the transaction block, SQLite rolls back its changes.
5. FastAPI converts the returned Python dictionary or list into JSON and sends it with the HTTP status.

## Database schema

The app creates `bank.db` in the project folder at startup.

| Table | Columns |
| --- | --- |
| `accounts` | `id` INTEGER primary key, `name` encrypted bytes, `balance` INTEGER paise starting at 0 |
| `transactions` | `id` INTEGER primary key, `account_id` INTEGER foreign key to `accounts.id`, `type` TEXT (`deposit` or `withdrawal`), `amount` INTEGER paise, `created_at` TEXT (UTC timestamp) |

One account can have many transactions. Each transaction belongs to one account. SQLite checks foreign keys on each connection.

## API endpoints

| Method | Path | Purpose | Success |
| --- | --- | --- | --- |
| POST | `/accounts` | Create an account | 201 |
| GET | `/accounts/{account_id}` | Read an account and balance | 200 |
| POST | `/accounts/{account_id}/deposit` | Add money | 200 |
| POST | `/accounts/{account_id}/withdraw` | Take out money | 200 |
| GET | `/accounts/{account_id}/transactions` | Read transaction history | 200 |

Send `amount` as a positive whole JSON number in **rupees**, such as `5000`. Responses use **paise** in `balance_paise` and `amount_paise`. Divide by 100 to get rupees. History amounts are positive and the transaction type tells you the direction. An account with no transactions returns an empty array.

The API returns 400 for a banking rule violation, 404 for a valid account ID that does not exist, and 422 for invalid input such as a blank name, a negative amount, or an ID of zero.

## Windows setup

Install Python 3.14 with the option to add Python to PATH. Extract the ZIP, open the `BankFlow-API` folder in VS Code, and open a PowerShell terminal in that folder.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -c "from secrets import token_bytes; open('bankflow.key', 'xb').write(token_bytes(32))"
python -m uvicorn main:app --reload
```

If PowerShell blocks activation, use the virtual environment's Python directly.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -c "from secrets import token_bytes; open('bankflow.key', 'xb').write(token_bytes(32))"
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

Run the key generation command once in the project folder. It creates a private 32-byte key and refuses to overwrite an existing key. Keep using the same key for the same database. Keep a private backup of the key separately from any database backup. Startup upgrades names in older databases while preserving account IDs, balances and history.

`main:app` tells Uvicorn to load the variable `app` from `main.py`. The reload flag restarts the server when Python files change. Stop it with Ctrl+C.

## Browser demo

Open [the BankFlow page](http://127.0.0.1:8000/) after starting Uvicorn. Create an account to fill in its ID automatically, or enter the ID of an existing account. Use the buttons to check the balance, view history, deposit, or withdraw. Enter amounts in whole rupees. The result displays balances and transaction amounts in paise.

## Swagger UI walkthrough and examples

Open [Swagger UI](http://127.0.0.1:8000/docs). For each request, expand the endpoint, click **Try it out**, fill in the fields, then click **Execute**. The examples assume a new database. Use the ID returned by your own first request throughout.

1. **Create a fictional account.** Send `POST /accounts` with `{"name":"Asha Rao"}`. Expect 201 and `{"id":1,"name":"Asha Rao","balance_paise":0}`.
2. **Deposit 5,000 rupees.** Send `POST /accounts/1/deposit` with `{"amount":5000}`. Expect 200 and `{"id":1,"name":"Asha Rao","balance_paise":500000}`.
3. **Withdraw 1,000 rupees.** Send `POST /accounts/1/withdraw` with `{"amount":1000}`. Expect 200 and `{"id":1,"name":"Asha Rao","balance_paise":400000}`.
4. **Check the balance.** Send `GET /accounts/1` with no body. Expect 200 and `{"id":1,"name":"Asha Rao","balance_paise":400000}`, which is 4,000 rupees.
5. **Read the history.** Send `GET /accounts/1/transactions`. Expect 200 and data like this, with timestamps from your own requests.

   ```json
   [
     {"id":1,"account_id":1,"type":"deposit","amount_paise":500000,"created_at":"2026-12-04 09:00:00"},
     {"id":2,"account_id":1,"type":"withdrawal","amount_paise":100000,"created_at":"2026-12-04 09:01:00"}
   ]
   ```

6. **Try an overdraft.** Send `POST /accounts/1/withdraw` with `{"amount":4001}`. Expect 400 and `{"detail":"Insufficient balance"}`. Repeat steps 4 and 5 to confirm the balance and history are unchanged.

## Automated tests

Run from the project folder with the virtual environment active. The server can be stopped.

```powershell
python -m pytest -q
```

If you skipped activation, run `.\.venv\Scripts\python.exe -m pytest -q`. Pytest gives each test a temporary database, so your demo accounts stay intact.

## Security considerations

The queries use `?` placeholders so SQLite treats supplied values as data. Validation rejects malformed amounts and IDs, and explicit transactions keep each successful balance change paired with a history row. Run the app on localhost with fictional data.

The app uses AES-256-GCM from the `cryptography` package to encrypt customer names before writing them to SQLite. Each name gets a fresh random nonce, which is stored with the ciphertext. The library checks the ciphertext during decryption. The key lives in `bankflow.key`, which Git ignores. A copy of the database alone cannot reveal the encrypted names without the key. Old database copies created before the upgrade can still contain plaintext names.

Balances and transaction history are readable in SQLite. The API returns decrypted names and uses local HTTP. Anyone who can reach the API can access accounts by ID.

## Project limitations

Account IDs are enough to read or change any account through the API. Amounts are entered in whole rupees. History is returned in one response. SQLite allows one writer at a time. The five endpoints cover only account creation, account lookup, deposits, withdrawals and history.

## Future improvements

Possible extensions include paginated history, authenticated account access with ownership checks, and duplicate request handling so a retried deposit can be recognized. Each would add behavior beyond this demo.

## Interview concepts

| Concept | Example from BankFlow |
| --- | --- |
| API | A contract for software to talk to software. A client sends a request and gets a response. |
| REST API | A way to design an HTTP API around resources such as accounts, using HTTP methods and status codes. |
| FastAPI | The Python framework that matches requests to functions and generates the API schema. |
| Endpoint | A method and path together, such as `GET /accounts/{account_id}`. |
| Decorator | The `@app.get(...)` line registers the function beneath it as a route. |
| Uvicorn | The server that listens for HTTP requests and passes them to the app. |
| Swagger UI | The browser page that lists endpoints and lets you send requests. |
| JSON | A text format used for request and response data, such as `{"amount":5000}`. |
| GET and POST | GET reads data. POST creates accounts or asks the server to change an account balance. |
| HTTP status codes | 200 means success, 201 means created, 400 means a banking rule failed, 404 means missing account, and 422 means validation failed. |
| Pydantic | The library that reads the model's field types and rules to check the JSON. |
| Input validation | Checking the shape and values of input, such as rejecting a decimal or boolean amount. |
| SQLite | A database engine that stores the two tables in one local file. |
| Primary and foreign keys | A primary key identifies a row. A foreign key points to a row in another table. |
| Database relationships | Many transaction rows can reference the same account ID. |
| CRUD | Create, Read, Update and Delete. The app creates accounts and history, reads both, and updates balances. There is no delete endpoint. |
| SELECT, INSERT and UPDATE | SELECT reads data, INSERT adds a row, and UPDATE changes an existing row. |
| SQL injection | Input can change SQL if it is pasted into the query text. Bound parameters keep the query instructions and values separate. |
| Database transaction | A group of database operations that succeed or are undone together. Here a deposit changes two tables. |
| ACID | Atomicity groups both writes. Consistency preserves rules such as a valid account reference. Isolation keeps overlapping writes from using the same old balance. Durability keeps committed data in the file after restart. |
| Commit and rollback | Commit saves the changes. Rollback undoes uncommitted changes after a failure. |
| Exception handling | An HTTPException signals an error status. If it leaves a database transaction block, the connection rolls back before FastAPI sends the response. |
| Automated testing | Pytest repeats requests and checks status codes and saved data through assertions. |
| Integer money | Integer paise represent exact amounts. Floating point arithmetic can round some decimal values. |

## Likely project interview questions

1. **Why did you build BankFlow?** To practise HTTP, input validation, SQL and transaction correctness in a small banking example.
2. **Why SQLite?** It uses a local file and Python includes the driver, so setup needs no separate database server.
3. **Where does the request enter the app?** Uvicorn receives it and FastAPI dispatches it to the matching route function.
4. **Where does the database get created?** The startup handler calls `initialize_database()`, which opens the file and creates any missing tables.
5. **How is the account ID assigned?** SQLite assigns it to the integer primary key on insert. The cursor exposes it through `lastrowid`.
6. **Where does the opening balance come from?** The accounts table has a default balance of zero.
7. **Why keep the current balance and a history table?** A lookup can read one account row while history records each movement.
8. **Why take whole rupees?** It gives the demo a simple input rule and a straightforward conversion to paise.
9. **Would the string `"100"` work as an amount?** No. The strict integer field requires a JSON number written as a whole integer.
10. **Can someone create an account with spaces as the name?** The validator trims surrounding spaces and rejects a name that becomes empty.
11. **How do you respond to a bad ID?** The app returns 422 for invalid input and 404 for a valid ID that has no row.
12. **Why is insufficient balance a 400?** The amount can pass validation and still violate an account's banking rule.
13. **What does `BEGIN IMMEDIATE` do?** It starts a write transaction before the balance is read.
14. **What happens if two withdrawals overlap?** One writer proceeds first. The next writer that acquires the lock reads the committed balance and checks it again.
15. **What if the history insert fails after the balance update?** The exception exits the transaction block and rolls back the update.
16. **What does a SQL cursor do here?** It gives access to the query result, such as the first matching row.
17. **Why use one connection per request?** The request can use and close its own connection without sharing it with other requests.
18. **What do the question marks in SQL mean?** They mark where SQLite binds values supplied separately from the statement.
19. **Why enable foreign keys?** SQLite then rejects a transaction that points to a nonexistent account.
20. **How do you keep tests away from demo data?** A fixture points the app to a new temporary database before startup.
21. **How does the history stay in order?** SQL sorts it by the increasing transaction ID, even when timestamps match.
22. **What would you add before allowing users to connect?** Authentication and account ownership checks, among other production security work.
23. **What happens if a successful deposit request gets retried?** Both requests can be applied. A future version could recognize retries with a unique request ID.
24. **How would you handle long histories?** Add a page size and a way to fetch the next page after the last transaction ID.

## Resume bullets

- Built a local FastAPI service with five REST endpoints for account creation, balance lookup, deposits, withdrawals and transaction history.
- Used parameterized SQLite queries and atomic writes to keep balances and history consistent, with integer paise for exact money arithmetic.
- Wrote and ran Pytest API tests using isolated SQLite databases to verify successful operations, input validation and unchanged data after rejected withdrawals.

## Code learning guide

1. Read the two table definitions and draw an arrow from `transactions.account_id` to `accounts.id`.
2. Read `database.py` line by line. Explain where the file lives, how a connection opens and why foreign keys are enabled.
3. Read the imports and startup registration in `main.py`. Follow the import back to `database.py`.
4. Read both Pydantic models. Try a valid amount, a string and a blank name in Swagger UI.
5. Follow account creation from the incoming name to the INSERT and returned ID.
6. Follow the GET request into `find_account()` and explain how the cursor returns a row.
7. Trace a deposit through `change_balance()`. Calculate the paise value by hand and locate both writes.
8. Trace a withdrawal through the same function. Explain when it starts its transaction and when it rejects the amount.
9. Read the history endpoint and follow the SQL ordering into the JSON list.
10. Read `test_api.py` and run the suite. Identify the request and assertions in each test.

Uvicorn loads `main.py`, which imports connection and setup functions from `database.py`. The tests import the same app and redirect it to temporary files. `requirements.txt` installs the libraries, `.gitignore` excludes local files, and this README gives the commands and demo steps.

### Two-minute project explanation

I built BankFlow to practise how a backend handles a request from HTTP through to the database. It is a local banking simulation with five endpoints. You can create a fictional account, read its balance, deposit or withdraw money, and view its transaction history. I demo it with Swagger UI.

FastAPI routes each request to a Python function, and Pydantic checks inputs like customer names and amounts. Clients enter a whole number of rupees. I multiply by 100, store integer paise and label the response fields with their units. SQLite stores accounts and transactions in two tables linked by the account ID. I use question mark placeholders to pass values to SQL safely.

For a deposit or withdrawal, I start a write transaction before reading the balance. This gives overlapping writers a chance to take turns and see the latest committed balance. The balance update and history insert commit together. An error rolls the changes back, and a withdrawal that exceeds the balance returns 400.

My tests call the app with FastAPI's TestClient and use a temporary database for each test. They check successful requests, invalid input, missing accounts, and the stored state after a rejected withdrawal. The app runs on localhost with fictional data and has no authentication or account ownership checks.
