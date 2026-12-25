import os
import sqlite3
import secrets
from functools import wraps

from flask import (
    Flask, abort, flash, redirect, render_template, request, session, url_for
)

import db

app = Flask(__name__)
app.secret_key = os.environ.get("SCHOOLHUB_SECRET_KEY") or secrets.token_hex(32)
db.init_db()


def get_csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return session["csrf_token"]


app.jinja_env.globals["csrf_token"] = get_csrf_token


@app.before_request
def csrf_protect():    
    if request.method == "POST":
        token = session.get("csrf_token")
        if not token or token != request.form.get("csrf_token"):
            abort(400, "Invalid CSRF token")
            
            
def login_required(view):            
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def role_required(*roles):    
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if session.get("role") not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


@app.route("/")    
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))

MAX_FAILED_LOGINS = 5
LOCKOUT_MINUTES = 15


@app.route("/login", methods=["GET", "POST"])
def login():    
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if username and db.count_recent_failed_logins(username, LOCKOUT_MINUTES) >= MAX_FAILED_LOGINS:
            db.log_activity(None, "login_blocked", username)
            flash(f"Too many failed attempts. Try again in {LOCKOUT_MINUTES} minutes.")
            return render_template("login.html"), 429
        user = db.verify_user(username, password)
        if user:
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            session["school_id"] = user["school_id"]
            db.log_activity(user["id"], "login", username)
            return redirect(url_for("dashboard"))
        db.log_activity(None, "failed_login", username)    
        flash("Invalid username or password.")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():    
    db.log_activity(session.get("user_id"), "logout")
    session.clear()
    return redirect(url_for("login"))
    
    
@app.route("/dashboard")
@login_required
def dashboard():
    school = None
    summary = None
    platform = None
    if session.get("role") == "school_admin":
        school = db.get_school(session["school_id"])
        summary = db.school_summary(session["school_id"])
    elif session.get("role") == "super_admin":
        platform = db.platform_summary()
    return render_template(
        "dashboard.html", 
        school=school, 
        summary=summary,
        platform=platform,
    )
    

@app.route("/activity")
@role_required("super_admin")
def activity():
    return render_template(
        "activity.html", logs=db.list_activity_logs(100)
    )

 
@app.route("/schools", methods=["GET", "POST"])
@role_required("super_admin")
def schools():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        code = request.form.get("code", "").strip().upper()
        plan_id = request.form.get("plan_id", type=int)
        if not name or not code or not plan_id:
            flash("Name, code and plan are required.")
        else:
            try:
                db.create_school(name, code, plan_id)
                db.log_activity(session["user_id"], "create_school", code)
                flash("School created.")
            except sqlite3.IntegrityError:
                flash("That school code is already in use.")
        return redirect(url_for("schools"))
    return render_template(
        "schools.html", schools=db.list_schools(), plans=db.list_plans()
    )


@app.route("/schools/<int:school_id>/status", methods=["POST"])
@role_required("super_admin")
def school_status(school_id):
    status = request.form.get("status")
    if status not in ("active", "suspended"):
        abort(400)
    db.set_school_status(school_id, status)
    db.log_activity(session["user_id"], "school_" + status, str(school_id))
    return redirect(url_for("schools"))   
 
 
@app.route("/schools/<int:school_id>/admin", methods=["POST"])
@role_required("super_admin")
def create_school_admin(school_id):
    if not db.get_school(school_id):
        abort(404)
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    if not username or len(password) < 8:
        flash("Username required and password must be at least 8 characters.")
    else:
        try:
            db.create_user(username, password, "school_admin", school_id)
            db.log_activity(session["user_id"], "create_school_admin", username)
            flash("School admin created.")
        except sqlite3.IntegrityError:
            flash("That username is already taken.")
    return redirect(url_for("schools"))
 

@app.route("/students", methods=["GET", "POST"])
@role_required("school_admin", "teacher")
def students():
    school = db.get_school(session["school_id"])
    if not school or school["status"] != "active":
        abort(403)
    if request.method == "POST":
        admission_no = request.form.get("admission_no", "").strip()
        full_name = request.form.get("full_name", "").strip()
        class_name = request.form.get("class_name", "").strip()
        parent_phone = request.form.get("parent_phone", "").strip()
        if not (admission_no and full_name and class_name):
            flash("Admission number, name and class are required.")
        elif db.count_students(school["id"]) >= school["max_students"]:
            flash("Student limit for your plan has been reached.")
        else:
            try:
                db.add_student(
                    school["id"], admission_no, full_name, class_name, parent_phone
                )
                db.log_activity(session["user_id"], "add_student", admission_no)
                flash("Student added.")
            except sqlite3.IntegrityError:
                flash("That admission number already exists in your school.")
        return redirect(url_for("students"))
    return render_template(
        "students.html", school=school, students=db.list_students(school["id"])
    )
        

def active_school():
    school = db.get_school(session["school_id"])
    if not school or school["status"] != "active":
        abort(403)
    return school
    

@app.route("/students/<int:student_id>", methods=["GET", "POST"])
@role_required("school_admin", "teacher")
def student_detail(student_id):
    school = active_school()
    student = db.get_student(school["id"], student_id)
    if not student:
        abort(404)
    if request.method == "POST":
        if session["role"] != "school_admin":
            abort(403)
        kind = request.form.get("kind")        
        amount = request.form.get("amount", type=float)
        if not amount or amount <= 0:
            flash("Enter an amount greater than zero.")
        elif kind == "fee":
            term = request.form.get("term", "").strip()
            if not term:
                flash("Term is required.")
            else:
                db.add_fee(student_id, term, amount)
                db.log_activity(
                    session["user_id"], "add_fee",
                    student["admission_no"] + " " + term + " " + str(amount),
                )
                flash("Fee added.")
        elif kind == "payment":
            method = request.form.get("method", "").strip()
            reference = request.form.get("reference", "").strip()
            if method not in ("M-Pesa", "Cash", "Bank"):
                flash("Choose a payment method.")
            elif method == "M-Pesa" and not reference:
                flash("M-Pesa payments need a reference code.")
            else:
                db.add_payment(student_id, amount, method, reference)
                db.log_activity(
                    session["user_id"], "add_payment",
                    student["admission_no"] + " " + method + " " + str(amount),
                )
                flash("Payment recorded.")
        else:
            abort(400)
        return redirect(url_for("student_detail", student_id=student_id))
    return render_template(
        "student_detail.html",
        student=student,
        fees=db.list_fees(student_id),
        payments=db.list_payments(student_id),
        totals=db.student_balance(student_id),
    )
    

@app.route("/students/<int:student_id>/edit", methods=["POST"])
@role_required("school_admin")
def edit_student(student_id):
    school = active_school()
    student = db.get_student(school["id"], student_id)
    if not student:
        abort(404)
    admission_no = request.form.get("admission_no", "").strip()
    full_name = request.form.get("full_name", "").strip()
    class_name = request.form.get("class_name", "").strip()
    parent_phone = request.form.get("parent_phone", "").strip()
    if not (admission_no and full_name and class_name):
        flash("Admission number, name and class are required.")
    else:
        try:
            db.update_student(
                school["id"], student_id,
                admission_no, full_name, class_name, parent_phone,
            )
            db.log_activity(session["user_id"], "edit_student", admission_no)
            flash("Student updated.")
        except sqlite3.IntegrityError:
            flash("That asmission number already exists in your school.")
    return redirect(url_for("student_detail", student_id=student_id))
    
    
@app.route("/students/<int:student_id>/delete", methods=["POST"])
@role_required("school_admin")
def delete_student(student_id):
    school = active_school()
    student = db.get_student(school["id"], student_id)
    if not student:
        abort(404)
    db.delete_student(school["id"], student_id)
    db.log_activity(
        session["user_id"], "delete_student", student["admission_no"]
    )
    flash("Student deleted.")
    return redirect(url_for("students"))


@app.route("/students/<int:student_id>/fees/<int:fee_id>/edit", methods=["POST"])
@role_required("school_admin")
def edit_fee(student_id, fee_id):
    school = active_school()
    student = db.get_student(school["id"], student_id)
    if not student:
        abort(404)
    term = request.form.get("term", "").strip()
    amount = request.form.get("amount", type=float)
    if not term or not amount or amount <= 0:
        flash("Term and an amount greater than zero are required.")
    elif not db.update_fee(school["id"], student_id, fee_id, term, amount):
        abort(404)
    else:
        db.log_activity(
            session["user_id"], "edit_fee",
            student["admission_no"] + " " + term + " " + str(amount),
        )
        flash("Fee updated.")
    return redirect(url_for("student_detail", student_id=student_id))
    
    
@app.route("/students/<int:student_id>/fees/<int:fee_id>/delete", methods=["POST"])
@role_required("school_admin")
def delete_fee(student_id, fee_id):
    school = active_school()
    student = db.get_student(school["id"], student_id)
    if not student:
        abort(404)
    if not db.delete_fee(school["id"], student_id, fee_id):
        abort(404)
    db.log_activity(
        session["user_id"], "delete_fee",
        student["admission_no"] + "#" + str(fee_id),
    )
    flash("Fee deleted.")
    return redirect(url_for("student_detail", student_id=student_id))
    
    
@app.route("/students/<int:student_id>/payments/<int:payment_id>/edit", methods=["POST"])
@role_required("school_admin")
def edit_payment(student_id, payment_id):
    school = active_school()
    student = db.get_student(school["id"], student_id)
    if not student:
        abort(404)
    amount = request.form.get("amount", type=float)
    method = request.form.get("method", "").strip()
    reference = request.form.get("reference", "").strip()
    if not amount or amount <= 0:
        flash("Enter an amount greater than zero.")
    elif method not in ("M-Pesa", "Cash", "Bank"):
        flash("Choose a payment method.")
    elif method == "M-Pesa" and not reference:
        flash("M-Pesa payments need a reference code.")
    elif not db.update_payment(
        school["id"], student_id, payment_id, amount, method, reference
    ):
        abort(404)
    else:
        db.log_activity(
            session["user_id"], "edit_payment",
            student["admission_no"] + " " + method + " " + str(amount),
        )
        flash("Payment updated.")
    return redirect(url_for("student_detail", student_id=student_id))
    
    
@app.route("/students/<int:student_id>/payments/<int:payment_id>/delete", methods=["POST"])
@role_required("school_admin")
def delete_payment(student_id, payment_id):
    school = active_school()
    student = db.get_student(school["id"], student_id)
    if not student:
        abort(404)
    if not db.delete_payment(school["id"], student_id, payment_id):
        abort(404)
    db.log_activity(
        session["user_id"], "delete_payment",
        student["admission_no"] + " #" + str(payment_id),
    )
    flash("Payment deleted.")
    return redirect(url_for("student_detail", student_id=student_id))
    

@app.route("/schools/<int:school_id>/sms", methods=["POST"])
@role_required("super_admin")
def update_sms_credits(school_id):
    school = db.get_school(school_id)
    if not school:
        abort(404)
    kind = request.form.get("kind")
    amount = request.form.get("amount", type=float)
    if not amount or amount <= 0:
        flash("Enter an SMS amount greater than zero.")
    elif kind == "add":
        db.add_sms_credits(school_id, amount)
        db.log_activity(
            session["user_id"], "sms_topup",
            school["code"] + " +" + str(amount),
        )
        flash("SMS credits added.")
    elif kind == "deduct":
        if db.deduct_sms_credits(school_id, amount):
            db.log_activity(
                session["user_id"], "sms_deduct",
                school["code"] + " -" + str(amount),
            )
            flash("SMS credits deducted.")
        else:
            flash("Insufficient SMS credit balance.")
    else:
        abort(400)
    return redirect(url_for("schools"))

            
if __name__ == "__main__":    
    app.run(debug=True)