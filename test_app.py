import pytest

import app as app_module
import backup
import db


def set_csrf(client, token="test-csrf"):
    with client.session_transaction() as sess:
        sess["csrf_token"] = token
    return token
    
    
def login(client, username, password):
    token = set_csrf(client)
    return client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": token},
        follow_redirects=False,
    )
    
    
def clear_session(client):
    with client.session_transaction() as sess:
        sess.clear()
        
        
@pytest.fixture
def env(tmp_path, monkeypatch):
    test_db = tmp_path / "test_hub.db"
    monkeypatch.setattr(db, "DB_PATH", str(test_db))
    db.init_db()
    app_module.app.config["TESTING"] = True
    
    db.create_school("Green Valley Academy", "GVA", 2)
    db.create_school("Sunview Academy", "SVA", 1)
    schools = {s["code"]: s for s in db.list_schools()}
    gva_id = schools["GVA"]["id"]
    sva_id = schools["SVA"]["id"]
    
    db.create_user("super_test", "password123", "super_admin")
    db.create_user("gva_admin", "password123", "school_admin", gva_id)
    db.create_user("gva_teacher", "password123", "teacher", gva_id)
    db.create_user("sva_admin", "password123", "school_admin", sva_id)
    
    db.add_student(gva_id, "GV001", "Amina Wanjiku", "Grade 5", "0700000001")
    student = db.list_students(gva_id)[0]
    db.add_fee(student["id"], "Term 1 2027", 15000)
    fee = db.list_fees(student["id"])[0]
    db.add_payment(student["id"], 5000, "M-Pesa", "QH12AB34CD")
    payment = db.list_payments(student["id"])[0]
    
    return {
        "client": app_module.app.test_client(),
        "gva_id": gva_id,
        "sva_id": sva_id,
        "student_id": student["id"],
        "fee_id": fee["id"],
        "payment_id": payment["id"],
    }
    
    
def test_login_logout_and_csrf(env):
    client = env["client"]
    
    # Unauthenticated redirect
    res = client.get("/dashboard")
    assert res.status_code == 302
    assert "/login" in res.headers["Location"]
    
    # Missing CSRF token rejected
    res = client.post("/login", data={"username": "gva_admin", "password": "password123"})
    assert res.status_code == 400
    
    # Wrong password rejected
    res = login(client, "gva_admin", "wrong")
    assert res.status_code == 200
    assert b"Invalid username or password." in res.data
    
    # Valid login works
    res = login(client, "gva_admin", "password123")
    assert res.status_code == 302
    assert "/dashboard" in res.headers["Location"]
    
    res = client.get("/dashboard")
    assert res.status_code == 200
    assert b"gva_admin" in res.data
    
    # Logout clears session_transaction
    token = set_csrf(client)
    res = client.post("/logout", data={"csrf_token": token})
    assert res.status_code == 302
    assert client.get("/dashboard").status_code == 302
    
    
def test_role_access(env):
    client = env["client"]
    sid = env["student_id"]
    gva_id = env["gva_id"]
    
    # school_admin cannot reach super_admin routes
    login(client, "gva_admin", "password123")
    assert client.get("/students").status_code == 200
    assert client.get("/schools").status_code == 403
    assert client.get("/activity").status_code == 403
    token = set_csrf(client)
    assert client.post(
        f"/schools/{gva_id}/sms",
        data={"kind": "add", "amount": "10", "csrf_token": token},
    ).status_code == 403
    
    #teacher can view students but cannot add fees or edit/delete students
    clear_session(client)
    login(client, "gva_teacher", "password123")
    assert client.get("/students").status_code == 200
    assert client.get(f"/students/{sid}").status_code == 200
    token = set_csrf(client)
    assert client.post(
        f"/students/{sid}",
        data={"kind": "fee", "term": "Term 2", "amount": "500", "csrf_token": token},
    ).status_code == 403
    assert client.post(f"/students/{sid}/edit", data={"csrf_token": token}).status_code == 403
    assert client.post(f"/students/{sid}/delete", data={"csrf_token": token}).status_code == 403
    
    # super_admin can reach schools & activity, not school students page
    clear_session(client)
    login(client, "super_test", "password123")
    assert client.get("/schools").status_code == 200
    assert client.get("/activity").status_code == 200
    assert client.get("/students").status_code == 403
    
    
def test_tenant_isolation_and_suspended_school(env):
    client = env["client"]    
    sid = env["student_id"]
    fid = env["fee_id"]
    pid = env["payment_id"]
    
    # School B admin cannot view, edit, or delete School A data
    login(client, "sva_admin", "password123")
    assert client.get(f"/students/{sid}").status_code == 404
    token = set_csrf(client)
    assert client.post(
        f"/students/{sid}/edit",
        data={
            "admission_no": "X", "full_name": "X",
            "class_name": "X", "parent_phone": "", "csrf_token": token,
        },
    ).status_code == 404
    assert client.post(f"/students/{sid}/delete", data={"csrf_token": token}).status_code == 404
    assert client.post(
        f"/students/{sid}/fees/{fid}/edit",
        data={"term": "X", "amount": "1", "csrf_token": token},
    ).status_code == 404
    assert client.post(
        f"/students/{sid}/fees/{fid}/delete", data={"csrf_token": token}
    ).status_code == 404
    assert client.post(
        f"/students/{sid}/payments/{pid}/edit",
        data={"amount": "1", "method": "Cash", "reference": "", "csrf_token": token},
    ).status_code == 404
    assert client.post(
        f"/students/{sid}/payments/{pid}/delete", data={"csrf_token": token}
    ).status_code == 404
    
    # Verify School A records are still intact
    assert db.get_student(env["gva_id"], sid) is not None
    assert len(db.list_fees(sid)) == 1
    assert len(db.list_payments(sid)) == 1
    
    # Suspended school is blocked
    db.set_school_status(env["gva_id"], "suspended")
    clear_session(client)
    login(client, "gva_admin", "password123")
    assert client.get("/students").status_code == 403
    
    
def test_fees_payment_and_balances(env):
    client = env["client"]
    sid = env["student_id"]
    pid = env["payment_id"]
    login(client, "gva_admin", "password123")
    
    assert db.student_balance(sid) == {"fees": 15000.0, "paid": 5000.0, "balance": 10000.0}
    
    # Empty M-Pesa reference blocked
    token = set_csrf(client)
    res = client.post(
        f"/students/{sid}",
        data={
            "kind": "payment", "amount": "1000",
            "method": "M-Pesa", "reference": "", "csrf_token": token,
        },
        follow_redirects=True,
    )
    assert b"M-Pesa payments need a reference code." in res.data
    assert db.student_balance(sid)["balance"] == 10000.0
    
    # Valid Cash payment updates balance
    res = client.post(
        f"/students/{sid}",
        data={
            "kind": "payment", "amount": "2000",
            "method": "Cash", "reference": "", "csrf_token": token,
        },
        follow_redirects=True,
    )
    assert db.student_balance(sid) == {"fees": 15000.0, "paid": 7000.0, "balance": 8000.0}
    
    # Edit payment updates balance
    client.post(
        f"/students/{sid}/payments/{pid}/edit",
        data={
            "amount": "6000", "method": "Bank",
            "reference": "BNK123", "csrf_token": token,
        },
    )
    assert db.student_balance(sid) == {"fees": 15000.0, "paid": 8000.0, "balance": 7000.0}
    
    # Delete payment updates balance and school summary
    client.post(f"/students/{sid}/payments/{pid}/delete", data={"csrf_token": token})
    assert db.school_summary(env["gva_id"]) == {
        "students": 1, "fees": 15000.0, "paid": 2000.0, "outstanding": 13000.0,
    }
    
    
def test_login_rate_limiting(env):
    client = env["client"]
    for _ in range(5):
        res = login(client, "lock_user", "wrong")
        assert res.status_code == 200
    res = login(client, "lock_user", "wrong")
    assert res.status_code == 429
    assert b"Too many failed attempts" in res.data
    
    
def test_sms_credits(env):
    client = env["client"]
    gva_id = env["gva_id"]
    login(client, "super_test", "password123")
    token = set_csrf(client)
    
    # Overdraft blocked
    res = client.post(
        f"/schools/{gva_id}/sms",
        data={"kind": "deduct", "amount": "50", "csrf_token": token},
        follow_redirects=True,
    )
    assert b"Insufficient SMS credit balance." in res.data
    assert db.get_school(gva_id)["sms_balance"] == 0.0
    
    # Top-up and valid deduct
    client.post(
        f"/schools/{gva_id}/sms",
        data={"kind": "add", "amount": "100", "csrf_token": token},
    )
    assert db.get_school(gva_id)["sms_balance"] == 100.0
    
    client.post(
        f"/schools/{gva_id}/sms",
        data={"kind": "deduct", "amount": "25", "csrf_token": token},
    )
    assert db.get_school(gva_id)["sms_balance"] == 75.0
    
    
def test_backup_creates_snapshot(env, tmp_path):
    snap = backup.create_backup(
        db_path=db.DB_PATH, backup_dir=tmp_path / "backups", keep=2
    )
    assert snap.exists()
    assert snap.stat().st_size > 0
    