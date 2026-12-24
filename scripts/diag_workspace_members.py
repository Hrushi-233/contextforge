"""Inspect workspaces/members in the real DB."""
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "data" / "runtime" / "contextforge.db"
con = sqlite3.connect(DB)
print("users:", con.execute("select id, email, role from users").fetchall())
print("workspaces:", con.execute("select id, name, created_by from workspaces").fetchall())
print("members:", con.execute("select id, workspace_id, user_id, role from workspace_members").fetchall())
row = con.execute("select sql from sqlite_master where name='workspace_members'").fetchone()
print("schema:", row[0] if row else None)
con.close()
