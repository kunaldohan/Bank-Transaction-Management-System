# pytest supplies fixtures and can run the same test with different inputs
import pytest
# closing releases test connections and token_bytes provides a temporary key
from contextlib import closing
from secrets import token_bytes
# testclient sends requests to fastapi in the test process
from fastapi.testclient import TestClient
# these imports give us the database setting and the app to test
import database
from main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    # each test gets its own database and pytest restores the setting afterward
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "bank.db")
    key_path = tmp_path / "bankflow.key"
    key_path.write_bytes(token_bytes(32))
    monkeypatch.setattr(database, "KEY_PATH", key_path)
    # entering this block runs startup before we send any requests
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def account_url(client):
    # use the returned id instead of assuming the database assigned a specific one
    response = client.post("/accounts", json={"name": "Asha Rao"})
    assert response.status_code == 201
    return f"/accounts/{response.json()['id']}"


def test_create_account(client):
    # check that the account starts empty and that we get its new id
    response = client.post("/accounts", json={"name": " Asha Rao "})
    assert response.status_code == 201
    assert response.json() == {"id": 1, "name": "Asha Rao", "balance_paise": 0}


def test_get_account(client, account_url):
    # a second request should read the saved account from sqlite
    response = client.get(account_url)
    assert response.status_code == 200
    assert response.json()["name"] == "Asha Rao"
    assert response.json()["balance_paise"] == 0


def test_names_are_encrypted(client):
    # identical names have different ciphertext because each gets a fresh nonce
    for _ in range(2):
        assert client.post("/accounts", json={"name": "Asha Rao"}).status_code == 201
    with closing(database.get_connection()) as conn:
        names = conn.execute("SELECT name FROM accounts ORDER BY id").fetchall()
    assert isinstance(names[0]["name"], bytes)
    assert b"Asha Rao" not in names[0]["name"]
    assert names[0]["name"] != names[1]["name"]
    assert client.get("/accounts/1").json()["name"] == "Asha Rao"


def test_existing_database_is_upgraded(tmp_path, monkeypatch):
    # simulate a database from before encryption with an existing balance
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "bank.db")
    key_path = tmp_path / "bankflow.key"
    key_path.write_bytes(token_bytes(32))
    monkeypatch.setattr(database, "KEY_PATH", key_path)
    with closing(database.get_connection()) as conn, conn:
        conn.execute("CREATE TABLE accounts (id INTEGER PRIMARY KEY, name TEXT, balance INTEGER)")
        conn.execute("INSERT INTO accounts VALUES (1, 'Asha Rao', 100)")

    # startup upgrades the name and a second startup can still decrypt it
    for _ in range(2):
        with TestClient(app) as test_client:
            assert test_client.get("/accounts/1").json() == {
                "id": 1, "name": "Asha Rao", "balance_paise": 100
            }
        with closing(database.get_connection()) as conn:
            assert isinstance(conn.execute("SELECT name FROM accounts").fetchone()["name"], bytes)

    # changing the key must fail startup instead of mixing keys in one database
    key_path.write_bytes(token_bytes(32))
    with pytest.raises(RuntimeError, match="Cannot decrypt account names"):
        with TestClient(app):
            pass


def test_deposit(client, account_url):
    # depositing five thousand rupees should store five hundred thousand paise
    response = client.post(f"{account_url}/deposit", json={"amount": 5000})
    assert response.status_code == 200
    assert response.json()["balance_paise"] == 500000


def test_withdraw(client, account_url):
    # start with enough money and check the remaining balance in paise
    client.post(f"{account_url}/deposit", json={"amount": 5000})
    response = client.post(f"{account_url}/withdraw", json={"amount": 1000})
    assert response.status_code == 200
    assert response.json()["balance_paise"] == 400000


def test_insufficient_balance(client, account_url):
    # a valid amount can still break a banking rule
    response = client.post(f"{account_url}/withdraw", json={"amount": 1})
    assert response.status_code == 400
    assert response.json() == {"detail": "Insufficient balance"}


@pytest.mark.parametrize("amount", [0, -1, "100", 1.5, 100.0, True, 2**63])
def test_invalid_amount(client, account_url, amount):
    # pydantic rejects each invalid amount before the endpoint runs
    response = client.post(f"{account_url}/deposit", json={"amount": amount})
    assert response.status_code == 422


@pytest.mark.parametrize("name", ["", "   ", 123])
def test_invalid_name(client, name):
    # a name needs some text after the surrounding spaces are removed
    assert client.post("/accounts", json={"name": name}).status_code == 422


def test_account_not_found(client):
    # a valid id that has no account gets 404 on every account route
    assert client.get("/accounts/99").status_code == 404
    assert client.get("/accounts/99/transactions").status_code == 404
    assert client.post("/accounts/99/deposit", json={"amount": 1}).status_code == 404
    assert client.post("/accounts/99/withdraw", json={"amount": 1}).status_code == 404


@pytest.mark.parametrize("account_id", ["abc", "0", "-1", str(2**63)])
def test_invalid_account_id(client, account_id):
    # invalid ids fail validation before sqlite receives them
    assert client.get(f"/accounts/{account_id}").status_code == 422


def test_transaction_history(client, account_url):
    # each change should show up in order with its type, amount and timestamp
    client.post(f"{account_url}/deposit", json={"amount": 5000})
    client.post(f"{account_url}/withdraw", json={"amount": 1000})
    response = client.get(f"{account_url}/transactions")
    assert response.status_code == 200
    history = response.json()
    assert len(history) == 2
    assert history[0]["type"] == "deposit"
    assert history[0]["amount_paise"] == 500000
    assert history[1]["type"] == "withdrawal"
    assert history[1]["amount_paise"] == 100000
    assert history[0]["created_at"]
    assert history[1]["created_at"]


def test_failed_withdrawal_preserves_data(client, account_url):
    # compare saved data before and after an unsuccessful request
    client.post(f"{account_url}/deposit", json={"amount": 100})
    account_before = client.get(account_url).json()
    history_url = f"{account_url}/transactions"
    history_before = client.get(history_url).json()
    response = client.post(f"{account_url}/withdraw", json={"amount": 101})
    assert response.status_code == 400
    assert client.get(account_url).json() == account_before
    assert client.get(history_url).json() == history_before
