# SchoolHub

A multi-tenant school management web app built with **Flask**, **SQLite**, **Tailwind CSS**, and **pytest**.

## Features

- **Multi-tenant isolation:** Each school's students, fees, and payments are isolated by school ID. Suspended schools are blocked from accessing tenant routes.
- **Role-based access control:** Three roles - `super_admin`, `school_admin`, and `teacher` - with route-level permission checks.
- **Fees & payments:** Full CRUD for students, term fees, and payments (`Cash`, `Bank`, `M-Pesa`), with required reference codes for M-Pesa payments and live balance summaries.
- **Platform management:** Super-admin dashboard with platform metrics, activity logs, and school SMS credit balances with overdraft protection.
- **Security:** Environment-based secret key (`SCHOOLHUB_SECRET_KEY`), CSRF token validation on state-changing requests, and login rate limiting (5 failed attempts triggers a 15-minute lockout).
- **Backups:** Safe SQLite snapshot backups via `backup.py` with automatic 10-file rotation.
- **Testing:** Automated `pytest` suite (`test_app.py`) running against isolated temporary databases.

## Tech Stack

- **Backend:** Python, Flask 
- **Database:** SQLite (`sqlite3`)
- **Frontend:** HTML, Tailwind CSS (Jinja2 templates)
- **Testing:** pytest

## Project Structure

- `app.py` - Flask routes, authentication, CSRF protection, rate limiting, and role checks
- `db.py` - SQLite schema (`plans`, `schools`, `users`, `students`, `fees`, `payments`, `activity_logs`) and data helpers
- `backup.py` - Safe SQLite snapshot backup utility with file rotation
- `test_app.py` - Automated tests (auth/CSRF, role access, tenant isolation, balances, rate limiting, SMS credits, backups)
- `templates/` - Jinja2 HTML templates
- `requirements.txt` - Python dependencies

## Local Setup (Windows CMD)

1. **Create and activate a virtual environment:**
   ```cmd
   python -m venv venv
   venv\Scripts\activate
   ```
   
2. **Install dependencies:**
   ```cmd   
   pip install -r requirements.txt
   ```
   
3. **Set your secret key:**
   ```cmd   
   set SCHOOLHUB_SECRET_KEY`=replace-with-a-random-secret-key
   ```
   
4. **Initialize the database and run the app:**
   ```cmd   
   python -c "import db; db.init_db()"
   python app.py
   ```
   *(Local data is stored in `hub.db`, which is ignored by Git.)*
   
## Running Tests

With `venv` active:

```cmd
pytest -v
```

ALL 7 test functions run against a temporary database so `hub.db` and `backups/` are never modified.   