"""為電話外送訂單新增欄位。

- tables.is_delivery:標記「外送」這個虛擬桌號
- orders.customer_phone / delivery_address / scheduled_at:訂購人與送達資訊

這次全是新增欄位,SQLite 與 Postgres 都支援 ADD COLUMN,不必重建資料表。
可重複執行,已存在的欄位會跳過。

用法:venv/Scripts/python.exe -m scripts.migrate_delivery_orders
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import inspect, text  # noqa: E402

from app.database import engine  # noqa: E402

NEW_COLUMNS = {
    "tables": [("is_delivery", "BOOLEAN DEFAULT 0")],
    "orders": [
        ("customer_phone", "VARCHAR"),
        ("delivery_address", "VARCHAR"),
        ("scheduled_at", "DATETIME"),
    ],
}


def main() -> None:
    with engine.begin() as connection:
        inspector = inspect(connection)
        added = []

        for table, columns in NEW_COLUMNS.items():
            existing = {c["name"] for c in inspector.get_columns(table)}
            for name, ddl in columns:
                if name in existing:
                    continue
                connection.execute(
                    text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
                )
                added.append(f"{table}.{name}")

        # 補上「外送」虛擬桌號,讓點餐頁選得到
        has_delivery = connection.execute(
            text("SELECT COUNT(*) FROM tables WHERE is_delivery = 1")
        ).scalar()
        if not has_delivery:
            connection.execute(
                text(
                    "INSERT INTO tables (name, is_takeout, is_delivery) "
                    "VALUES ('外送', 0, 1)"
                )
            )
            added.append("tables:『外送』")

        print("已新增:" + "、".join(added) if added else "已經是最新結構,不需要異動")


if __name__ == "__main__":
    main()
