"""把 order_items 調整成可存客製化餐點。

- menu_item_id 改為可為空(客製化餐點沒有對應的菜單品項)
- 新增 custom_name 欄位

SQLite 不支援移除 NOT NULL,必須重建資料表;Postgres 直接 ALTER 即可。
可重複執行,已經改過就跳過。

用法:venv/Scripts/python.exe -m scripts.migrate_custom_items
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import inspect, text  # noqa: E402

from app.database import engine  # noqa: E402


def already_migrated(connection) -> bool:
    columns = {c["name"]: c for c in inspect(connection).get_columns("order_items")}
    return "custom_name" in columns and columns["menu_item_id"]["nullable"]


def migrate_sqlite(connection) -> None:
    connection.execute(text("PRAGMA foreign_keys=OFF"))
    connection.execute(text("""
        CREATE TABLE order_items_new (
            id INTEGER NOT NULL,
            order_id INTEGER NOT NULL,
            menu_item_id INTEGER,
            custom_name VARCHAR,
            quantity INTEGER NOT NULL,
            unit_price NUMERIC(10, 2) NOT NULL,
            note VARCHAR,
            PRIMARY KEY (id),
            FOREIGN KEY(order_id) REFERENCES orders (id),
            FOREIGN KEY(menu_item_id) REFERENCES menu_items (id)
        )
    """))
    connection.execute(text("""
        INSERT INTO order_items_new
            (id, order_id, menu_item_id, custom_name, quantity, unit_price, note)
        SELECT id, order_id, menu_item_id, NULL, quantity, unit_price, note
        FROM order_items
    """))
    connection.execute(text("DROP TABLE order_items"))
    connection.execute(text("ALTER TABLE order_items_new RENAME TO order_items"))
    connection.execute(text("PRAGMA foreign_keys=ON"))


def migrate_postgres(connection) -> None:
    connection.execute(
        text("ALTER TABLE order_items ALTER COLUMN menu_item_id DROP NOT NULL")
    )
    connection.execute(
        text("ALTER TABLE order_items ADD COLUMN IF NOT EXISTS custom_name VARCHAR")
    )


def main() -> None:
    with engine.begin() as connection:
        before = connection.execute(text("SELECT COUNT(*) FROM order_items")).scalar()

        if already_migrated(connection):
            print("已經是最新結構,不需要異動")
            return

        if engine.dialect.name == "sqlite":
            migrate_sqlite(connection)
        else:
            migrate_postgres(connection)

        after = connection.execute(text("SELECT COUNT(*) FROM order_items")).scalar()
        if before != after:
            raise RuntimeError(f"資料筆數不符,遷移前 {before} 筆、遷移後 {after} 筆")
        print(f"完成,{after} 筆明細資料保留完整")


if __name__ == "__main__":
    main()
