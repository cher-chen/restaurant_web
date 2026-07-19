"""把「已結帳」從出餐狀態中拆出來。

原本 orders.status 是 pending → in_kitchen → completed → paid 的單一線性狀態,
把「出餐」與「付款」混為一談,導致先付款的訂單會從廚房看板上消失。

改為兩個獨立維度:
- 出餐狀態:orders.status(pending / in_kitchen / completed)
- 付款狀態:由 payments 有沒有對應紀錄決定(payments.order_id 已有唯一限制)

因此本次遷移只需把 status='paid' 的訂單改回 'completed',款項紀錄原封不動。

安全檢查:若有訂單 status='paid' 卻沒有付款紀錄,代表資料本來就不一致。
直接改成 completed 會讓它變成「未付款」而憑空多出應收帳款,所以先中止並列出來讓人確認。

用法:venv/Scripts/python.exe -m scripts.migrate_split_payment_status
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text  # noqa: E402

from app.database import engine  # noqa: E402


def main() -> None:
    with engine.begin() as connection:
        paid_count = connection.execute(
            text("SELECT COUNT(*) FROM orders WHERE status = 'paid'")
        ).scalar()

        if not paid_count:
            print("沒有 status='paid' 的訂單,不需要異動")
            return

        orphans = connection.execute(text("""
            SELECT id FROM orders
            WHERE status = 'paid'
              AND id NOT IN (SELECT order_id FROM payments)
            ORDER BY id
        """)).scalars().all()

        if orphans:
            raise SystemExit(
                "中止:以下訂單標記為已結帳,但沒有付款紀錄:"
                f"{orphans}\n"
                "請先確認這些訂單究竟有沒有收到錢,補上 payments 紀錄或改掉狀態後再執行。"
            )

        payments_before = connection.execute(
            text("SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM payments")
        ).one()

        connection.execute(
            text("UPDATE orders SET status = 'completed' WHERE status = 'paid'")
        )

        payments_after = connection.execute(
            text("SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM payments")
        ).one()

        if payments_before != payments_after:
            raise RuntimeError("款項紀錄在遷移過程中被更動,已回滾")

        print(
            f"完成:{paid_count} 筆訂單的出餐狀態由 paid 改為 completed;"
            f"付款紀錄維持 {payments_after[0]} 筆、合計 {payments_after[1]}"
        )


if __name__ == "__main__":
    main()
