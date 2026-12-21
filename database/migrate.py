import argparse
import os
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS_DIR = PROJECT_ROOT / "database" / "migrations"

load_dotenv(PROJECT_ROOT / ".env")


def get_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
        connection_timeout=5
    )


def load_migrations():
    return sorted(MIGRATIONS_DIR.glob("*.sql"))


def split_sql(sql_content):
    """
    Split simple SQL migration files into statements.

    This runner supports ordinary DDL/DML statements.
    It does not support stored procedures or triggers.
    """

    lines = [
        line for line in sql_content.splitlines()
        if not line.strip().startswith("--")
    ]

    cleaned_sql = "\n".join(lines)

    return [
        statement.strip()
        for statement in cleaned_sql.split(";")
        if statement.strip()
    ]


def dry_run():
    migrations = load_migrations()

    print("=" * 55)
    print("QURANBUDDIES DATABASE MIGRATION CHECK")
    print("=" * 55)

    if not migrations:
        print("No migration files found.")
        return

    for migration in migrations:
        sql = migration.read_text(encoding="utf-8")
        statements = split_sql(sql)

        print(f"\nMigration: {migration.name}")
        print(f"SQL statements: {len(statements)}")
        print("Status: Ready for review")

    print("\nDRY RUN COMPLETE")
    print("No database changes were made.")


def apply_migrations():
    migrations = load_migrations()

    if not migrations:
        print("No migration files found.")
        return

    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                migration_name VARCHAR(255) PRIMARY KEY,
                applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.commit()

        for migration in migrations:

            cursor.execute(
                "SELECT migration_name FROM schema_migrations "
                "WHERE migration_name = %s",
                (migration.name,)
            )

            if cursor.fetchone():
                print(f"Already applied: {migration.name}")
                continue

            print(f"\nApplying: {migration.name}")

            sql_content = migration.read_text(encoding="utf-8")
            statements = split_sql(sql_content)

            for statement in statements:
                cursor.execute(statement)

            cursor.execute(
                "INSERT INTO schema_migrations (migration_name) "
                "VALUES (%s)",
                (migration.name,)
            )

            connection.commit()

            print(f"Successfully applied: {migration.name}")

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="QuranBuddies database migration runner"
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply pending migrations to MySQL"
    )

    args = parser.parse_args()

    if args.apply:
        apply_migrations()
    else:
        dry_run()
