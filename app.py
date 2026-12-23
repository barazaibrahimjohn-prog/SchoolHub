import secrets
from functools import wraps

from flask import (
    Flask, abort, flash, redirect, render_template, request, session, url_for
)

import db

app = Flask(__name__)
app.secret_key = "change-this-before-real-use"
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
            return view(*args **kwargs)
        return wrapped
    return decorator


@app.route("/")    
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():    
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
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
    return render_template("dashboard.html")
    
    
if __name__ == "__main__":    
    app.run(debug=True)