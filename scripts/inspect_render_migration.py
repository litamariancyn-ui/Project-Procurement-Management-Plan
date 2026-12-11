"""Read-only comparison of the local SQLite source and Render Postgres target."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, func, inspect, select

APP_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_DIR))

from migrate_sqlite_to_render import SOURCE_DB, row_key, rows_match


def main() -> None:
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        raise SystemExit("DATABASE_URL is not set.")
    if not SOURCE_DB.is_file():
        raise SystemExit("The local SQLite source database was not found.")

    # Import app/model metadata only after checking paths. Importing the app does
    # not initialize or migrate the target database.
    from app import app
    from models import db

    source_engine = create_engine(
        f"sqlite:///{SOURCE_DB.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    try:
        with source_engine.connect() as source_connection, app.app_context():
            source_connection.exec_driver_sql("PRAGMA query_only=ON")
            source_connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            check = source_connection.exec_driver_sql("PRAGMA quick_check").scalar_one()
            if check != "ok":
                raise SystemExit("The local SQLite source failed its integrity check.")

            target_inspector = inspect(db.engine)
            target_tables = set(target_inspector.get_table_names())
            model_tables = set(db.metadata.tables)
            unexpected = sorted(target_tables - model_tables)

            print("Read-only Render migration inspection")
            print("Counts and comparison totals only; no row contents are displayed.")
            print("table | source | render | identical | changed | source_only | render_only | schema")

            for table in db.metadata.sorted_tables:
                source_rows = [
                    dict(row)
                    for row in source_connection.execute(select(table)).mappings().all()
                ]
                source_count = len(source_rows)
                if table.name not in target_tables:
                    print(
                        f"{table.name} | {source_count} | 0 | 0 | 0 | "
                        f"{source_count} | 0 | missing table"
                    )
                    continue

                target_count = db.session.execute(
                    select(func.count()).select_from(table)
                ).scalar_one()
                target_columns = {
                    column["name"]
                    for column in target_inspector.get_columns(table.name)
                }
                missing_columns = set(table.columns.keys()) - target_columns
                if missing_columns:
                    print(
                        f"{table.name} | {source_count} | {target_count} | 0 | 0 | "
                        f"0 | 0 | missing columns: {','.join(sorted(missing_columns))}"
                    )
                    continue

                primary_key_columns = list(table.primary_key.columns)
                source_by_key = {
                    row_key(row, primary_key_columns): row for row in source_rows
                }
                target_rows = db.session.execute(select(table)).mappings().all()
                identical = 0
                changed = 0
                render_keys = set()
                for target_row in target_rows:
                    key = row_key(target_row, primary_key_columns)
                    render_keys.add(key)
                    source_row = source_by_key.get(key)
                    if source_row is None:
                        continue
                    if rows_match(target_row, source_row, list(table.columns.keys())):
                        identical += 1
                    else:
                        changed += 1

                source_keys = set(source_by_key)
                source_only = len(source_keys - render_keys)
                render_only = len(render_keys - source_keys)
                print(
                    f"{table.name} | {source_count} | {target_count} | {identical} | "
                    f"{changed} | {source_only} | {render_only} | ok"
                )

            if unexpected:
                print("Render-only tables: " + ", ".join(unexpected))
    finally:
        source_engine.dispose()


if __name__ == "__main__":
    main()
