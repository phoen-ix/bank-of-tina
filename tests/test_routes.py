import json
from datetime import date, datetime
from decimal import Decimal


def test_index_page(client, app):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Bank of Tina" in response.data
    # The empty state (the e2e suite's shared stack always has users).
    assert b"No users yet." in response.data
    assert b"No transactions yet." in response.data


def test_add_user(client, app):
    with app.app_context():
        response = client.post(
            "/user/add",
            data={
                "name": "Alice",
                "email": "alice@example.com",
                "email_opt_in": "1",
                "email_transactions": "last3",
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        from extensions import db
        from models import User

        user = db.session.execute(db.select(User).filter_by(name="Alice")).scalar()
        assert user is not None
        assert user.email == "alice@example.com"


def test_deposit(client, app):
    with app.app_context():
        from extensions import db
        from models import User

        user = User(name="Bob", email="bob@example.com")
        db.session.add(user)
        db.session.commit()
        user_id = user.id

        response = client.post(
            "/transaction/add",
            data={
                "transaction_type": "deposit",
                "user_id": str(user_id),
                "amount": "50.00",
                "description": "Test deposit",
                "date": "",
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        user = db.session.get(User, user_id)
        assert user.balance == Decimal("50.00")


def test_withdrawal(client, app):
    with app.app_context():
        from extensions import db
        from models import User

        user = User(name="Carol", email="carol@example.com", balance=Decimal("100.00"))
        db.session.add(user)
        db.session.commit()
        user_id = user.id

        response = client.post(
            "/transaction/add",
            data={
                "transaction_type": "withdrawal",
                "user_id": str(user_id),
                "amount": "30.00",
                "description": "Test withdrawal",
                "date": "",
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        user = db.session.get(User, user_id)
        assert user.balance == Decimal("70.00")


def test_delete_transaction_reverses_balance(client, app):
    with app.app_context():
        from extensions import db
        from models import Transaction, User

        user = User(name="Dave", email="dave@example.com", balance=Decimal("0"))
        db.session.add(user)
        db.session.commit()

        # Create a deposit
        client.post(
            "/transaction/add",
            data={
                "transaction_type": "deposit",
                "user_id": str(user.id),
                "amount": "25.00",
                "description": "To delete",
                "date": "",
            },
        )

        user = db.session.get(User, user.id)
        assert user.balance == Decimal("25.00")

        tx = db.session.execute(db.select(Transaction).filter_by(description="To delete")).scalar()
        assert tx is not None

        response = client.post(f"/transaction/{tx.id}/delete", follow_redirects=True)
        assert response.status_code == 200

        user = db.session.get(User, user.id)
        assert user.balance == Decimal("0")


def test_api_users_removed(client, app):
    """The unused /api/users endpoint leaked every balance and was removed."""
    assert client.get("/api/users").status_code == 404


def test_expense_with_items_json(client, app, make_user):
    with app.app_context():
        buyer = make_user(name="Buyer", email="buyer@test.com", balance=Decimal("0"))
        debtor = make_user(name="Debtor", email="debtor@test.com", balance=Decimal("0"))

        items = [
            {"name": "Pizza", "price": "10.00", "debtor_id": str(debtor.id)},
            {"name": "Drink", "price": "5.00", "debtor_id": str(debtor.id)},
        ]
        response = client.post(
            "/transaction/add",
            data={
                "transaction_type": "expense",
                "buyer_id": str(buyer.id),
                "description": "Lunch",
                "items_json": json.dumps(items),
                "date": "",
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        from extensions import db
        from models import User

        buyer = db.session.get(User, buyer.id)
        debtor = db.session.get(User, debtor.id)
        assert buyer.balance == Decimal("15.00")
        assert debtor.balance == Decimal("-15.00")


def test_edit_transaction_balance_reversal(client, app, make_user):
    with app.app_context():
        from extensions import db
        from models import Transaction

        user = make_user(name="EditUser", balance=Decimal("0"))

        client.post(
            "/transaction/add",
            data={
                "transaction_type": "deposit",
                "user_id": str(user.id),
                "amount": "100.00",
                "description": "Original",
                "date": "",
            },
        )

        tx = db.session.execute(db.select(Transaction).filter_by(description="Original")).scalar()
        response = client.post(
            f"/transaction/{tx.id}/edit",
            data={
                "description": "Updated",
                "amount": "50.00",
                "to_user_id": str(user.id),
                "date": "",
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        from models import User

        user = db.session.get(User, user.id)
        assert user.balance == Decimal("50.00")


def test_search_text_query(client, app, make_user):
    with app.app_context():
        user = make_user(name="SearchUser")
        client.post(
            "/transaction/add",
            data={
                "transaction_type": "deposit",
                "user_id": str(user.id),
                "amount": "10",
                "description": "UniqueSearchTerm",
                "date": "",
            },
        )
        client.post(
            "/transaction/add",
            data={"transaction_type": "deposit", "user_id": str(user.id), "amount": "5", "description": "OtherTerm"},
        )
        response = client.get("/search?q=UniqueSearchTerm")
        assert response.status_code == 200
        # The query is echoed in the search boxes: look at the result rows.
        assert b"<td>UniqueSearchTerm</td>" in response.data
        assert b"<td>OtherTerm</td>" not in response.data


def test_search_type_filter(client, app, make_user):
    with app.app_context():
        user = make_user(name="TypeFilter")
        client.post(
            "/transaction/add",
            data={
                "transaction_type": "deposit",
                "user_id": str(user.id),
                "amount": "10",
                "description": "TypeTest",
                "date": "",
            },
        )
        response = client.get("/search?type=deposit")
        assert response.status_code == 200
        assert b"TypeTest" in response.data

        response = client.get("/search?type=withdrawal")
        assert response.status_code == 200
        assert b"TypeTest" not in response.data


def test_search_date_range(client, app, make_user):
    with app.app_context():
        user = make_user(name="DateFilter")
        client.post(
            "/transaction/add",
            data={
                "transaction_type": "deposit",
                "user_id": str(user.id),
                "amount": "10",
                "description": "DateTest",
                "date": "2024-06-15T10:00",
            },
        )
        for day in ("2024-05-31T10:00", "2024-07-01T10:00"):
            client.post(
                "/transaction/add",
                data={
                    "transaction_type": "deposit",
                    "user_id": str(user.id),
                    "amount": "1",
                    "description": "Outside",
                    "date": day,
                },
            )
        response = client.get("/search?date_from=2024-06-01&date_to=2024-06-30")
        assert response.status_code == 200
        assert b"<td>DateTest</td>" in response.data
        assert b"<td>Outside</td>" not in response.data


def test_search_amount_range(client, app, make_user):
    with app.app_context():
        user = make_user(name="AmountFilter")
        client.post(
            "/transaction/add",
            data={
                "transaction_type": "deposit",
                "user_id": str(user.id),
                "amount": "50",
                "description": "AmountTest",
                "date": "",
            },
        )
        for amount in ("39", "61"):
            client.post(
                "/transaction/add",
                data={
                    "transaction_type": "deposit",
                    "user_id": str(user.id),
                    "amount": amount,
                    "description": "Outside",
                },
            )
        response = client.get("/search?amount_min=40&amount_max=60")
        assert response.status_code == 200
        assert b"<td>AmountTest</td>" in response.data
        assert b"<td>Outside</td>" not in response.data


def test_user_detail_page(client, app, make_user):
    with app.app_context():
        user = make_user(name="DetailUser", balance=Decimal("123.45"))
        response = client.get(f"/user/{user.id}")
        assert response.status_code == 200
        assert b"DetailUser" in response.data


def test_user_edit(client, app, make_user):
    with app.app_context():
        user = make_user(name="EditMe", email="editme@test.com")
        response = client.post(
            f"/user/{user.id}/edit",
            data={
                "name": "Edited",
                "email": "edited@test.com",
                "created_at": "2024-01-01",
                "email_opt_in": "1",
                "email_transactions": "last3",
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        from extensions import db
        from models import User

        u = db.session.get(User, user.id)
        assert u.name == "Edited"
        assert u.email == "edited@test.com"


def test_member_since_is_the_local_date(client, app, make_user):
    # 23:30 UTC on Jan 1 is already Jan 2 in Vienna: shown, edited and stored as Jan 2.
    with app.app_context():
        from extensions import db
        from helpers import set_setting, to_local
        from models import User

        set_setting("timezone", "Europe/Vienna")
        user = make_user(name="Late", email="late@test.com")
        user.created_at = datetime(2026, 1, 1, 23, 30)
        db.session.commit()
        page = client.get(f"/user/{user.id}").data.decode()
        assert '<dd class="col-sm-8">2026-01-02</dd>' in page
        assert 'name="created_at" value="2026-01-02"' in page

        data = {"name": "Late", "email": "late@test.com", "created_at": "2026-03-05"}
        client.post(f"/user/{user.id}/edit", data=data)
        db.session.expire_all()
        assert to_local(db.session.get(User, user.id).created_at).date() == date(2026, 3, 5)


def test_toggle_user_active(client, app, make_user):
    with app.app_context():
        user = make_user(name="ToggleMe")
        assert user.is_active is True

        client.post(f"/user/{user.id}/toggle-active", follow_redirects=True)
        from extensions import db
        from models import User

        u = db.session.get(User, user.id)
        assert u.is_active is False


def test_duplicate_name_validation(client, app, make_user):
    with app.app_context():
        make_user(name="DupName", email="dup1@test.com")
        response = client.post(
            "/user/add",
            data={
                "name": "DupName",
                "email": "dup2@test.com",
            },
            follow_redirects=True,
        )
        assert response.status_code == 200
        assert b"already exists" in response.data


def test_duplicate_email_validation(client, app, make_user):
    with app.app_context():
        make_user(name="User1", email="same@test.com")
        user2 = make_user(name="User2", email="other@test.com")
        response = client.post(
            f"/user/{user2.id}/edit",
            data={
                "name": "User2",
                "email": "same@test.com",
                "created_at": "2024-01-01",
            },
            follow_redirects=True,
        )
        assert response.status_code == 200
        assert b"Another user with that email" in response.data


def test_deposit_with_notes(client, app, make_user):
    with app.app_context():
        user = make_user(name="NotesUser")
        client.post(
            "/transaction/add",
            data={
                "transaction_type": "deposit",
                "user_id": str(user.id),
                "amount": "10",
                "description": "Noted Deposit",
                "notes": "Some important notes",
                "date": "",
            },
        )
        from extensions import db
        from models import Transaction

        tx = db.session.execute(db.select(Transaction).filter_by(description="Noted Deposit")).scalar()
        assert tx is not None
        assert tx.notes == "Some important notes"


def test_withdrawal_overdraw(client, app, make_user):
    with app.app_context():
        user = make_user(name="Overdraw", balance=Decimal("10"))
        response = client.post(
            "/transaction/add",
            data={
                "transaction_type": "withdrawal",
                "user_id": str(user.id),
                "amount": "20",
                "description": "Overdraw",
                "date": "",
            },
            follow_redirects=True,
        )
        assert response.status_code == 200
        from extensions import db
        from models import User

        u = db.session.get(User, user.id)
        assert u.balance == Decimal("-10.00")


def test_pwa_manifest(client, app):
    response = client.get("/manifest.json")
    assert response.status_code == 200
    data = json.loads(response.data)
    assert data["name"] == "Bank of Tina"
    assert "icons" in data


def test_transactions_list_page(client, app, make_user):
    with app.app_context():
        user = make_user(name="ListUser")
        client.post(
            "/transaction/add",
            data={
                "transaction_type": "deposit",
                "user_id": str(user.id),
                "amount": "10",
                "description": "ListTest",
                "date": "",
            },
        )
        response = client.get("/transactions")
        assert response.status_code == 200
        assert b"ListTest" in response.data


def test_add_transaction_get(client, app, make_user):
    with app.app_context():
        make_user(name="Picker")
        make_user(name="Gone", is_active=False)
        html = client.get("/transaction/add").data.decode()
        assert ">Picker</option>" in html
        assert ">Gone</option>" not in html


def test_edit_transaction_receipt_removal(client, app, make_user):
    with app.app_context():
        from extensions import db
        from models import Transaction

        user = make_user(name="ReceiptUser")
        client.post(
            "/transaction/add",
            data={
                "transaction_type": "deposit",
                "user_id": str(user.id),
                "amount": "10",
                "description": "WithReceipt",
                "date": "",
            },
        )
        tx = db.session.execute(db.select(Transaction).filter_by(description="WithReceipt")).scalar()
        tx.receipt_path = "some/fake/path.pdf"
        db.session.commit()

        response = client.post(
            f"/transaction/{tx.id}/edit",
            data={
                "description": "WithReceipt",
                "amount": "10",
                "to_user_id": str(user.id),
                "remove_receipt": "1",
                "date": "",
            },
            follow_redirects=True,
        )
        assert response.status_code == 200

        tx = db.session.get(Transaction, tx.id)
        assert tx.receipt_path is None


def test_search_has_receipt(client, app, make_user):
    with app.app_context():
        from extensions import db
        from models import Transaction

        user = make_user(name="ReceiptSearch")
        client.post(
            "/transaction/add",
            data={
                "transaction_type": "deposit",
                "user_id": str(user.id),
                "amount": "10",
                "description": "NoReceipt",
                "date": "",
            },
        )
        client.post(
            "/transaction/add",
            data={
                "transaction_type": "deposit",
                "user_id": str(user.id),
                "amount": "20",
                "description": "HasReceipt",
                "date": "",
            },
        )
        tx = db.session.execute(db.select(Transaction).filter_by(description="HasReceipt")).scalar()
        tx.receipt_path = "some/path.pdf"
        db.session.commit()

        response = client.get("/search?has_receipt=1")
        assert response.status_code == 200
        assert b"HasReceipt" in response.data
        assert b"NoReceipt" not in response.data
