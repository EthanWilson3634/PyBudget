import sqlite3

conn = sqlite3.connect("budget.db")
cursor = conn.cursor()

cursor.execute("DROP TABLE IF EXISTS goals")

cursor.execute("""
CREATE TABLE goals (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL CHECK(type IN ('Monthly', 'Sink')),
    target_amount REAL NOT NULL DEFAULT 0,
    current_amount REAL NOT NULL DEFAULT 0,
    monthly_contribution REAL DEFAULT 0
)
""")

conn.commit()
conn.close()

print("Goals table dropped and recreated.")
