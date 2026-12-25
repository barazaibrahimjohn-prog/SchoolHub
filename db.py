import sqlite3

from werkzeug.security import check_password_hash, generate_password_hash

DB_PATH = "hub.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS plans (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    price_per_term REAL NOT NULL,
    max_students INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS schools (
    id INTEGER PRIMARY KEY,        
    name TEXT NOT NULL,
    code TEXT NOT NULL UNIQUE,
    plan_id INTEGER NOT NULL REFERENCES plans(id),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'suspended')),
    sms_balance REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL
        CHECK (role IN ('super_admin', 'school_admin', 'teacher')),
    school_id INTEGER REFERENCES schools(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY,
    school_id INTEGER NOT NULL REFERENCES schools(id) ON DELETE CASCADE,
    admission_no TEXT NOT NULL,
    full_name TEXT NOT NULL,
    class_name TEXT NOT NULL,
    parent_phone TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (school_id, admission_no)
);

CREATE TABLE IF NOT EXISTS fees (
    id INTEGER PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    term TEXT NOT NULL,
    amount REAL NOT NULL CHECK (amount > 0)
);

CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY,    
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    amount REAL NOT NULL CHECK (amount > 0),
    method TEXT NOT NULL,
    reference TEXT,
    paid_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS activity_logs (
    id INTEGER PRIMARY KEY,    
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    detail TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT OR IGNORE INTO plans (name, price_per_term, max_students) VALUES
    ('Basic', 5000, 100),    
    ('Standard', 12000, 500),
    ('Premium', 25000, 2000);
"""


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn
    
    
def init_db():    
    conn = get_conn()
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()
    
    
def create_user(username, password, role, school_id=None):    
    conn = get_conn()
    conn.execute(
        "INSERT INTO users (username, password_hash, role, school_id) "
        "VALUES (?, ?, ?, ?)",
        (username, generate_password_hash(password), role, school_id),
    )    
    conn.commit()
    conn.close()
    
    
def verify_user(username, password):    
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM users WHERE username = ?", (username,)
    ).fetchone()
    conn.close()
    if row and check_password_hash(row["password_hash"], password):
        return dict(row)
    return None


def log_activity(user_id, action, detail=None):    
    conn = get_conn()
    conn.execute(
        "INSERT INTO activity_logs (user_id, action, detail) VALUES (?, ?, ?)",
        (user_id, action, detail),
    )    
    conn.commit()
    conn.close()
    

def list_plans():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM plans ORDER BY id").fetchall()
    conn.close()
    return [dict(r) for r in rows]
    
    
def list_schools():
    conn = get_conn()        
    rows = conn.execute(
        "SELECT s.*, p.name AS plan_name, "
        "(SELECT COUNT(*) FROM students st WHERE st.school_id = s.id) "
        "AS student_count "
        "FROM schools s JOIN plans p ON p.id = s.plan_id ORDER BY s.id"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def create_school(name, code, plan_id):
    conn = get_conn()
    conn.execute(
        "INSERT INTO schools (name, code, plan_id) VALUES (?, ?, ?)",
        (name, code, plan_id),
    )
    conn.commit()
    conn.close()    
    

def set_school_status(school_id, status):
    conn = get_conn()
    conn.execute("UPDATE schools SET status = ? WHERE id = ?", (status, school_id))
    conn.commit()
    conn.close()

 
def get_school(school_id):
    conn = get_conn()
    row = conn.execute(
        "SELECT s.*, p.name AS plan_name, p.max_students "
        "FROM schools s JOIN plans p ON p.id = s.plan_id WHERE s.id = ?",
        (school_id,),
    ).fetchone()
    conn.close()
    return dict(row) if row else None
    
 
def list_students(school_id):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM students WHERE school_id = ? ORDER BY full_name",
        (school_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def count_students(school_id):
    conn = get_conn()
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM students WHERE school_id = ?", (school_id,)
    ).fetchone()
    conn.close()
    return row["n"]
    

def add_student(school_id, admission_no, full_name, class_name, parent_phone):
    conn = get_conn()
    conn.execute(
        "INSERT INTO students "
        "(school_id, admission_no, full_name, class_name, parent_phone) "
        "VALUES (?, ?, ?, ?, ?)",
        (school_id, admission_no, full_name, class_name, parent_phone),
    )
    conn.commit()
    conn.close()
    
        
def get_student(school_id, student_id):
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM students WHERE id = ? AND school_id = ?",
        (student_id, school_id),
    ).fetchone()
    conn.close()
    return dict(row) if row else None

    
def list_fees(student_id):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM fees WHERE student_id = ? ORDER BY id", (student_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

    
def add_fee(student_id, term, amount):
    conn = get_conn()
    conn.execute(
        "INSERT INTO fees (student_id, term, amount) VALUES (?, ?, ?)",
        (student_id, term, amount),
    )
    conn.commit()
    conn.close()
    
    
def list_payments(student_id):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM payments WHERE student_id = ? ORDER BY id", (student_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
    
    
def add_payment(student_id, amount, method, reference):
    conn = get_conn()
    conn.execute(
        "INSERT INTO payments (student_id, amount, method, reference) "
        "VALUES (?, ?, ?, ?)",
        (student_id, amount, method, reference),
    )
    conn.commit()
    conn.close()
    
    
def student_balance(student_id):    
    conn = get_conn()
    fees = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) AS t FROM fees WHERE student_id = ?",
        (student_id,),
    ).fetchone()["t"]
    paid = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) AS t FROM payments WHERE student_id = ?",
        (student_id,),
    ).fetchone()["t"]
    conn.close()
    return {"fees": fees, "paid": paid, "balance": fees - paid}
    

def school_summary(school_id):
    conn = get_conn()
    students = conn.execute(
        "SELECT COUNT(*) AS n FROM students WHERE school_id = ?",
        (school_id,),
    ).fetchone()["n"]
    fees = conn.execute(
        "SELECT COALESCE(SUM(f.amount), 0) AS t "
        "FROM fees f JOIN students s ON s.id = f.student_id "
        "WHERE s.school_id = ?",
        (school_id,),
    ).fetchone()["t"]
    paid = conn.execute(
        "SELECT COALESCE(SUM(p.amount), 0) AS t "
        "FROM payments p JOIN students s ON s.id = p.student_id "
        "WHERE s.school_id = ?",
        (school_id,),
    ).fetchone()["t"]
    conn.close()
    return {
        "students": students,
        "fees": fees,
        "paid": paid,
        "outstanding": fees - paid,
    }
    

def platform_summary():
    conn = get_conn()
    status_rows = conn.execute(
        "SELECT status, COUNT(*) AS n from schools GROUP BY status"
    ).fetchall()
    by_status = {"active": 0, "suspended": 0}
    for r in status_rows:
        by_status[r["status"]] = r["n"]
    plan_rows = conn.execute(
        "SELECT p.name, p.price_per_term, "
        "COUNT(s.id) AS school_count, "
        "COALESCE(SUM(CASE WHEN s.status = 'active' THEN 1 ELSE 0 END), 0) AS active_count, "
        "COALESCE(SUM(CASE WHEN s.status = 'active' THEN p.price_per_term ELSE 0 END), 0) AS revenue "
        "FROM plans p LEFT JOIN schools s ON s.plan_id = p.id "
        "GROUP BY p.id, p.name, p.price_per_term ORDER BY p.id"
    ).fetchall()
    plans = [dict(r) for r in plan_rows]
    total_students = conn.execute(
        "SELECT COUNT(*) AS n FROM students"
    ).fetchone()["n"]
    conn.close()
    return {
        "by_status": by_status,
        "plans": plans,
        "total_schools": by_status["active"] + by_status["suspended"],
        "total_students": total_students,
        "total_revenue": sum(p["revenue"] for p in plans),
    }
    
    
def list_activity_logs(limit=100):
    conn = get_conn()
    rows = conn.execute(
        "SELECT a.id, a.action, a.detail, a.created_at, "
        "COALESCE(u.username, 'unknown') AS username "
        "FROM activity_logs a LEFT JOIN users u ON u.id = a.user_id "
        "ORDER BY a.id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
    

def update_student(
    school_id, student_id, admission_no, full_name, class_name, parent_phone
):
    conn = get_conn()
    cur = conn.execute(
        "UPDATE students "
        "SET admission_no = ?, full_name = ?, class_name = ?, parent_phone = ? "
        "WHERE id = ? AND school_id = ?",
        (admission_no, full_name, class_name, parent_phone, student_id, school_id),
    )
    conn.commit()
    conn.close()
    return cur.rowcount > 0
    
    
def delete_student(school_id, student_id):
    conn = get_conn()
    cur = conn.execute(
        "DELETE FROM students WHERE id = ? AND school_id = ?",
        (student_id, school_id),
    )
    conn.commit()
    conn.close()
    return cur.rowcount > 0


def update_fee(school_id, student_id, fee_id, term, amount):
    conn = get_conn()
    cur = conn.execute(
        "UPDATE fees SET term = ?, amount = ? " 
        "WHERE id = ? AND student_id = ? "
        "AND student_id IN (SELECT id FROM students WHERE school_id = ?)",
        (term, amount, fee_id, student_id, school_id),
    )
    conn.commit()
    conn.close()
    return cur.rowcount > 0


def delete_fee(school_id, student_id, fee_id):
    conn = get_conn()
    cur = conn.execute(
        "DELETE FROM fees "
        "WHERE id = ? AND student_id = ? "
        "AND student_id IN (SELECT id FROM students WHERE school_id = ?)",
        (fee_id, student_id, school_id),
    )
    conn.commit()
    conn.close()
    return cur.rowcount > 0


def update_payment(school_id, student_id, payment_id, amount, method, reference):
    conn = get_conn()
    cur = conn.execute(
        "UPDATE payments SET amount = ?, method = ?, reference = ? "
        "WHERE id = ? AND student_id = ? "
        "AND student_id IN (SELECT id FROM students WHERE school_id = ?)",
        (amount, method, reference, payment_id, student_id, school_id),
    )
    conn.commit()
    conn.close()
    return cur.rowcount > 0


def delete_payment(school_id, student_id, payment_id):
    conn = get_conn()
    cur = conn.execute(
        "DELETE FROM payments "
        "WHERE id = ? AND student_id = ? "
        "AND student_id IN (SELECT id FROM students WHERE school_id = ?)",
        (payment_id, student_id, school_id),
    )
    conn.commit()
    conn.close()
    return cur.rowcount > 0


def count_recent_failed_logins(username, minutes=15):
    conn = get_conn()
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM activity_logs "
        "WHERE action = 'failed_login' AND LOWER(detail) = LOWER(?) "
        "AND created_at >= datetime('now', ?)",
        (username, f"-{int(minutes)} minutes"),
    ).fetchone()
    conn.close()
    return row["n"]


def add_sms_credits(school_id, amount):
    if amount <= 0:
        return False
    conn = get_conn()
    cur = conn.execute(
        "UPDATE schools SET sms_balance = sms_balance + ? WHERE id = ?",
        (amount, school_id),
    )
    conn.commit()
    conn.close()
    return cur.rowcount > 0
    
    
def deduct_sms_credits(school_id, amount):
    if amount <= 0:
        return False
    conn = get_conn()
    cur = conn.execute(
        "UPDATE schools SET sms_balance = sms_balance - ? "
        "WHERE id = ? AND sms_balance >= ?",
        (amount, school_id, amount),
    )
    conn.commit()
    conn.close()
    return cur.rowcount > 0

 
if __name__ == "__main__":    
    init_db()
    conn = get_conn()
    tables = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    print([t["name"] for t in tables])
    plans = conn.execute("SELECT name FROM plans ORDER BY id").fetchall()
    print([p["name"] for p in plans])
    conn.close()