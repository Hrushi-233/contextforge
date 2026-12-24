"""Add the psycopg pins to requirements.lock.txt.

The lock file was UTF-16LE (a PowerShell redirection artifact), which most
tools can't read as text — convert it to UTF-8 while inserting the new pins.
"""
from pathlib import Path

LOCK = Path(__file__).resolve().parents[1] / "backend" / "requirements.lock.txt"
raw = LOCK.read_bytes()

if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
    text = raw.decode("utf-16")
    print("converted UTF-16 -> UTF-8")
else:
    text = raw.decode("utf-8")

text = text.replace("\r\n", "\n")
lines = [ln for ln in text.split("\n") if ln.strip() != ""]

if any(ln.startswith("psycopg==") for ln in lines):
    print("psycopg already present")
else:
    out: list[str] = []
    inserted = False
    for ln in lines:
        out.append(ln)
        if not inserted and ln.startswith("pandas=="):
            out.append("psycopg==3.2.13")
            out.append("psycopg-binary==3.2.13")
            inserted = True
    if not inserted:
        raise SystemExit("anchor line 'pandas==…' not found")
    lines = out
    print("inserted psycopg pins")

LOCK.write_text("\n".join(lines) + "\n", encoding="utf-8")

for i, ln in enumerate(lines):
    if ln.startswith(("pandas", "psycopg", "pydantic==")):
        print(f"  {i}: {ln}")
print(f"total lines: {len(lines)}")
