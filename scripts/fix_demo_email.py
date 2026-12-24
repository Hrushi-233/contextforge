"""One-off: rename demo user email (reserved .local TLD rejected by EmailStr)."""
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "data" / "runtime" / "contextforge.db"
con = sqlite3.connect(DB)
cur = con.execute(
    "update users set email=? where email=?",
    ("demo@contextforge.dev", "demo@contextforge.local"),
)
con.commit()
print("rows updated:", cur.rowcount)
print(con.execute("select id, email, role from users").fetchall())
con.close()
