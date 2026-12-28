import sqlite3
from getpass import getpass
from werkzeug.security import generate_password_hash

username = "achraf"

password = getpass("Create your admin password: ")
confirm = getpass("Confirm your password: ")

if len(password) < 12:
    print("Password must contain at least 12 characters.")

elif password != confirm:
    print("Passwords do not match.")

else:
    connection = sqlite3.connect("database.db")
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        )
    """)

    password_hash = generate_password_hash(password)

    cursor.execute("""
        INSERT OR REPLACE INTO admins (username, password_hash)
        VALUES (?, ?)
    """, (username, password_hash))

    connection.commit()
    connection.close()

    print("Admin account created successfully!")