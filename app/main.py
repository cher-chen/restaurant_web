from fastapi import FastAPI

from app.database import Base, engine
from app.routers import auth, kitchen, menu, orders, reports

Base.metadata.create_all(bind=engine)

app = FastAPI(title="餐廳點餐系統")

app.include_router(orders.router)
app.include_router(kitchen.router)
app.include_router(menu.router)
app.include_router(reports.router)
app.include_router(auth.router)


@app.get("/")
def health_check():
    return {"status": "ok"}
