"""Read-only connection check for the dedicated Bot 1 PAPER exit journal."""
import os


def verify(connect):
    with connect() as db:
        with db.transaction(), db.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute("SELECT to_regclass('bot1_paper_exit.intent')")
            if cursor.fetchone()[0] is None:
                raise RuntimeError("Bot 1 exit journal schema is missing")
            cursor.execute("""
                SELECT
                    has_schema_privilege('bot1_paper_exit', 'USAGE'),
                    has_schema_privilege('bot1_paper_exit', 'CREATE'),
                    has_table_privilege('bot1_paper_exit.intent', 'SELECT'),
                    has_table_privilege('bot1_paper_exit.intent', 'INSERT'),
                    has_any_column_privilege('bot1_paper_exit.intent', 'UPDATE'),
                    has_table_privilege('bot1_paper_exit.intent', 'DELETE'),
                    has_table_privilege('bot1_paper_exit.intent', 'TRUNCATE'),
                    pg_has_role(c.relowner, 'USAGE') OR r.rolsuper
                FROM pg_class c
                JOIN pg_roles r ON r.rolname = current_user
                WHERE c.oid = 'bot1_paper_exit.intent'::regclass
            """)
            required = (True, False, True, True, False, False, False, False)
            if cursor.fetchone() != required:
                raise RuntimeError("Bot 1 journal runner permissions do not match the restricted role")
            cursor.execute("SELECT session, symbol, action, client_id, quantity "
                           "FROM bot1_paper_exit.intent LIMIT 0")


def main():
    import psycopg

    dsn = os.environ.get("BOT1_PAPER_EXIT_JOURNAL_DSN", "").strip()
    if not dsn:
        raise SystemExit("BOT1_PAPER_EXIT_JOURNAL_DSN is required")
    try:
        verify(lambda: psycopg.connect(dsn, connect_timeout=10))
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (psycopg.Error, ValueError):
        raise SystemExit("Bot 1 journal connection or read-only query failed") from None
    print("Bot 1 journal preflight passed: restricted runner, read-only transaction, zero writes")


if __name__ == "__main__":
    main()
