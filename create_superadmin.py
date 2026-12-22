import getpass

import db

db.init_db()
username = input("Super admin username: ").strip()
password = getpass.getpass("Password (min 8 characters, typing is hidden): ")

if not username or len(password) < 8:
    print("Username required and password must be at least 8 characters.")
else:
    db.create_user(username, password, "super_admin")
    print("Super admin created:", username)