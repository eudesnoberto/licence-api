"""Operações locais de MySQL. Execute com api/.venv/Scripts/python.exe."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))
import config
import db

TABLES = ("devices", "blocked_devices", "access_logs", "license_history", "admin_users", "users", "password_resets")


def compose(*arguments, **kwargs):
    return subprocess.run(
        ["docker", "compose", "--env-file", str(ROOT / "api/.env"), "-f", str(ROOT / "compose.yaml"), *arguments],
        check=True, **kwargs,
    )


def require_empty(connection):
    with connection.cursor() as cursor:
        cursor.execute("SHOW TABLES")
        for row in cursor.fetchall():
            table = next(iter(row.values()))
            cursor.execute("SELECT COUNT(*) AS n FROM `" + table.replace("`", "``") + "`")
            if cursor.fetchone()["n"]:
                raise RuntimeError("Destino contem dados. Restaure em outro banco vazio; preserve um backup.")


def import_sqlite(source):
    """Recupera um backup legado sem substituir contas, IDs ou hashes."""
    with sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True) as original:
        if original.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise RuntimeError("Backup SQLite reprovado na verificacao de integridade")
        original.row_factory = sqlite3.Row
        # Cria as mesmas tabelas usadas pela API, sem cadastrar contas ficticias.
        if config.ADMIN_BOOTSTRAP_ENABLED:
            raise RuntimeError("Defina ADMIN_BOOTSTRAP_ENABLED=false para importar.")
        db.init_db()
        with db.get_conn() as target:
            require_empty(target)
            counts = {}
            try:
                for table in TABLES:
                    if not original.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                        continue
                    rows = original.execute('SELECT * FROM "' + table + '" ORDER BY id').fetchall()
                    if not rows:
                        counts[table] = 0
                        continue
                    columns = rows[0].keys()
                    with target.cursor() as cursor:
                        cursor.execute("SHOW COLUMNS FROM `" + table + "`")
                        available = {column["Field"] for column in cursor.fetchall()}
                        if not set(columns) <= available:
                            raise RuntimeError("Colunas do backup diferem do esquema: " + table)
                        fields = ",".join("`" + name + "`" for name in columns)
                        placeholders = ",".join(["%s"] * len(columns))
                        cursor.executemany(f"INSERT INTO `{table}` ({fields}) VALUES ({placeholders})", [tuple(row) for row in rows])
                        cursor.execute(f"SELECT {fields} FROM `{table}` ORDER BY id")
                        restored = cursor.fetchall()
                        canonical = lambda value: None if value is None else str(value)
                        actual = [[canonical(row[col]) for col in columns] for row in restored]
                        expected = [[canonical(row[col]) for col in columns] for row in rows]
                        if actual != expected:
                            raise RuntimeError("Conferencia integral dos registros falhou: " + table)
                    counts[table] = len(rows)
                target.commit()
            except Exception:
                target.rollback()
                raise
    print(json.dumps(counts, ensure_ascii=False))


def backup():
    folder = ROOT / "backups"
    folder.mkdir(exist_ok=True)
    output = folder / ("protecao_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".sql")
    try:
        with output.open("xb") as stream:
            compose("exec", "-T", "mysql", "sh", "-c",
                    'MYSQL_PWD="$MYSQL_PASSWORD" exec mysqldump -u"$MYSQL_USER" --single-transaction '
                    '--no-tablespaces --set-gtid-purged=OFF --hex-blob "$MYSQL_DATABASE"', stdout=stream)
    except Exception:
        print("Backup incompleto preservado em " + str(output), file=sys.stderr)
        raise
    print(output)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("up", "stop", "status", "wait", "init", "backup", "import-sqlite", "restore-sql"))
    parser.add_argument("source", nargs="?", type=Path)
    parser.add_argument("--database", help="Banco novo para restauracao, com prefixo protecao_")
    args = parser.parse_args()
    if args.database:
        if args.operation not in {"restore-sql", "import-sqlite"} or not re.fullmatch(r"protecao_[a-zA-Z0-9_]+", args.database):
            parser.error("--database exige restauracao e nome protecao_...")
        if not re.fullmatch(r"\w+", config.MYSQL_USER):
            parser.error("Usuario MySQL fora do formato esperado")
        sql = (f"CREATE DATABASE IF NOT EXISTS `{args.database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci; "
               f"GRANT ALL ON `{args.database}`.* TO '{config.MYSQL_USER}'@'%';")
        compose("exec", "-T", "mysql", "sh", "-c",
                'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot', input=sql.encode())
        config.MYSQL_DATABASE = args.database
    if args.operation == "up":
        compose("up", "-d", "--wait", "--wait-timeout", "180", "mysql")
    elif args.operation == "stop":
        compose("stop", "mysql")
    elif args.operation == "status":
        compose("ps")
    elif args.operation == "wait":
        db.wait_for_mysql()
        print("MySQL pronto")
    elif args.operation == "init":
        db.init_db()
        print("Esquema pronto")
    elif args.operation == "backup":
        backup()
    elif args.operation == "import-sqlite":
        if not args.source or not args.source.is_file():
            parser.error("Informe o arquivo SQLite existente")
        import_sqlite(args.source)
    elif args.operation == "restore-sql":
        if not args.source or not args.source.is_file():
            parser.error("Informe o dump SQL existente")
        with args.source.open(encoding="utf-8", errors="replace") as stream:
            if any(re.match(r"\s*(?:USE\s|(?:CREATE|DROP)\s+DATABASE\s)", line, re.I) for line in stream):
                raise RuntimeError("Dump deve conter somente tabelas, sem troca ou exclusao de banco.")
        with db._get_mysql_connection() as connection:
            require_empty(connection)
        with args.source.open("rb") as stream:
            compose("exec", "-T", "mysql", "sh", "-c",
                    'MYSQL_PWD="$MYSQL_PASSWORD" exec mysql -u"$MYSQL_USER" "$1"',
                    "restore", config.MYSQL_DATABASE, stdin=stream)
        print("Dump importado no destino vazio")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Nao reproduzir SQL nem parametros que possam conter credenciais.
        print("Operacao interrompida: " + (str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__), file=sys.stderr)
        sys.exit(1)
