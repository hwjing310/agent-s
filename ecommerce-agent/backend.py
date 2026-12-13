import os
import sqlite3
from pathlib import Path
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer
from database import DomainError, Store
from schemas import DraftInput

ROOT = Path(__file__).resolve().parent


def create_app(path=None, tokens=None, clock=None):
    # 与命令行入口保持一致：项目内 .env 优先，根目录 .env 仅作补缺
    load_dotenv(ROOT / ".env")
    load_dotenv(ROOT.parent / ".env")
    if tokens is None:
        alice, bob = os.getenv("DEMO_ALICE_TOKEN", ""), os.getenv("DEMO_BOB_TOKEN", "")
        if (min(len(alice), len(bob)) < 16 or alice == bob
                or alice.startswith("replace_") or bob.startswith("replace_")):
            raise ValueError("请配置两个不同且不少于16字符的演示令牌")
        tokens = {alice: "alice", bob: "bob"}
    store = Store(path or ROOT / "data" / "backend" / "shop.db", clock)
    app, bearer = FastAPI(title="模拟电商服务"), HTTPBearer(auto_error=False)
    app.state.store = store

    def current_user(credentials=Depends(bearer)):
        user = tokens.get(credentials.credentials) if credentials else None
        if not user:
            raise HTTPException(401, "无效身份凭据", headers={"WWW-Authenticate": "Bearer"})
        return user

    @app.exception_handler(DomainError)
    async def domain_error(request, exc):
        return JSONResponse(status_code=exc.status, content={"detail": exc.message})

    @app.exception_handler(sqlite3.OperationalError)
    async def database_error(request, exc):
        return JSONResponse(status_code=503, content={"detail": "数据库暂不可用"})

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/me")
    def me(user=Depends(current_user)):
        return {"user_id": user}

    @app.get("/products")
    def products(q: str = Query(min_length=1, max_length=200), user=Depends(current_user)):
        return store.products(q)

    @app.get("/orders")
    def orders(user=Depends(current_user)):
        return store.orders(user)

    @app.get("/orders/{order_id}")
    def order(order_id: str, user=Depends(current_user)):
        return store.order(user, order_id)

    @app.get("/orders/{order_id}/logistics")
    def logistics(order_id: str, user=Depends(current_user)):
        return store.logistics(user, order_id)

    @app.get("/orders/{order_id}/eligibility")
    def eligibility(order_id: str, user=Depends(current_user)):
        return store.check(user, order_id)

    @app.post("/drafts")
    def prepare(data: DraftInput, user=Depends(current_user)):
        return store.prepare(user, data.model_dump())

    @app.get("/drafts")
    def drafts(user=Depends(current_user)):
        return store.drafts(user)

    @app.get("/drafts/{draft_id}")
    def draft(draft_id: str, user=Depends(current_user)):
        return store.draft(user, draft_id)

    @app.post("/drafts/{draft_id}/confirm")
    def confirm(draft_id: str, user=Depends(current_user),
                idempotency_key: str = Header(alias="Idempotency-Key")):
        return store.confirm(user, draft_id, idempotency_key)

    @app.get("/requests")
    def requests(user=Depends(current_user)):
        return store.requests(user)

    @app.get("/requests/{request_id}")
    def request_status(request_id: str, user=Depends(current_user)):
        return store.request(user, request_id)

    return app
