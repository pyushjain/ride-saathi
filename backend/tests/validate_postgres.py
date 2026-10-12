"""Run migrations and account tests against a brand-new local PostgreSQL cluster only.

Usage: .venv/bin/python tests/validate_postgres.py (requires initdb, pg_ctl, createdb).
Creates files under /tmp, uses a private Unix socket, and always stops its own cluster.
"""
import os
from pathlib import Path
import subprocess
import tempfile
import sys


def main():
    with tempfile.TemporaryDirectory(prefix="ride-saathi-lean-pg-") as directory:
        root = Path(directory)
        data = root / "data"
        log = root / "postgres.log"
        subprocess.run(["initdb", "-D", str(data), "-A", "trust", "--no-locale", "-E", "UTF8"], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["pg_ctl", "-D", str(data), "-l", str(log), "-o", f"-k {root} -p 55483 -c listen_addresses=''", "-w", "start"], check=True, stdout=subprocess.DEVNULL)
        try:
            subprocess.run(["createdb", "-h", str(root), "-p", "55483", "lean_mvp_test"], check=True)
            env = dict(os.environ, DATABASE_URL=f"postgresql+psycopg:///lean_mvp_test?host={root}&port=55483")
            subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True)
            subprocess.run([sys.executable, "-m", "alembic", "check"], env=env, check=True)
            subprocess.run([sys.executable, "-m", "alembic", "downgrade", "base"], env=env, check=True)
            subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True)
            env["TEST_DATABASE_URL"] = env["DATABASE_URL"]
            subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_accounts.py"], env=env, check=True)
        finally:
            subprocess.run(["pg_ctl", "-D", str(data), "-m", "fast", "-w", "stop"], check=True, stdout=subprocess.DEVNULL)
    print("Disposable PostgreSQL migration and account validation passed.")


if __name__ == "__main__":
    main()
