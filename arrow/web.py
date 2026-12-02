"""Web app: briefing form, strategy review, launch, daily optimisation, approvals.

Run locally:  python -m arrow.web   (then open http://127.0.0.1:8000)
"""

from __future__ import annotations

import base64
import contextlib
import os
import secrets
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .scheduler import DailyScheduler
from .service import ArrowService, Store
from .strategy import Brief

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


def _authorized(header: str | None, password: str) -> bool:
    if not header or not header.lower().startswith("basic "):
        return False
    try:
        _, _, given = base64.b64decode(header[6:]).decode().partition(":")
    except Exception:
        return False
    return secrets.compare_digest(given.encode(), password.encode())


def create_app(service: ArrowService | None = None, password: str | None = None,
               scheduler: bool = False) -> FastAPI:
    svc = service or ArrowService(store=Store(os.environ.get("ARROW_DB", "arrow.sqlite")))
    sched = DailyScheduler(svc, hour=int(os.environ.get("ARROW_DAILY_HOUR", "7")))

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        if scheduler:
            sched.start()
        yield
        sched.stop()

    app = FastAPI(title="Arrow", lifespan=lifespan)
    app.state.svc = svc
    app.state.scheduler = sched
    password = password if password is not None else os.environ.get("ARROW_PASSWORD", "")

    if password:
        @app.middleware("http")
        async def basic_auth(request: Request, call_next):
            if request.url.path in ("/health", "/static/logo.svg") or _authorized(
                    request.headers.get("authorization"), password):
                return await call_next(request)
            return PlainTextResponse("Inloggen vereist", status_code=401,
                                     headers={"WWW-Authenticate": 'Basic realm="Arrow"'})

    app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "static")), name="static")

    @app.get("/health")
    def health():
        return {"ok": True}

    def back(cid: str) -> RedirectResponse:
        return RedirectResponse(f"/campaigns/{cid}", status_code=303)

    def get_or_404(cid: str):
        try:
            return svc.store.get(cid)
        except KeyError:
            raise HTTPException(404, "campagne niet gevonden")

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        return TEMPLATES.TemplateResponse(request, "index.html", {
            "campaigns": svc.store.all(),
            "claude": type(svc.strategist).__name__ == "ClaudeStrategist",
            "meta": svc.meta_config is not None,
        })

    @app.post("/campaigns")
    def create(
        name: str = Form(...), url: str = Form(...), description: str = Form(...),
        audience: str = Form(...), price: float = Form(...), margin: float = Form(50),
        differentiators: str = Form(""), forbidden_claims: str = Form(""),
        daily_budget: float = Form(50), n_angles: int = Form(8),
    ):
        brief = Brief(
            name=name, url=url, description=description, audience=audience, price=price,
            margin=max(0.01, min(margin / 100, 1.0)), differentiators=differentiators,
            forbidden_claims=[c.strip() for c in forbidden_claims.split(",") if c.strip()],
            daily_budget=daily_budget,
        )
        c = svc.create(brief, n_angles=max(2, min(n_angles, 20)), background=True)
        return back(c.id)

    @app.get("/campaigns/{cid}", response_class=HTMLResponse)
    def detail(request: Request, cid: str):
        c = get_or_404(cid)
        arms = sorted(c.arms, key=lambda a: (a.status != "active", -a.daily_budget))
        return TEMPLATES.TemplateResponse(request, "campaign.html", {"c": c, "arms": arms})

    @app.post("/campaigns/{cid}/launch")
    def launch(cid: str):
        get_or_404(cid)
        try:
            svc.launch(cid)
        except ValueError as e:
            raise HTTPException(400, str(e))
        return back(cid)

    @app.post("/campaigns/{cid}/run")
    def run(cid: str, days: int = Form(1)):
        get_or_404(cid)
        try:
            for _ in range(max(1, min(days, 60))):
                svc.run_day(cid)
        except ValueError as e:
            raise HTTPException(400, str(e))
        return back(cid)

    @app.post("/campaigns/{cid}/approve/{angle_id}")
    def approve(cid: str, angle_id: str, decision: str = Form("approve")):
        get_or_404(cid)
        try:
            svc.approve(cid, angle_id, approve=decision == "approve")
        except KeyError:
            raise HTTPException(404, "geen openstaand voorstel")
        return back(cid)

    @app.post("/campaigns/{cid}/opportunities")
    def opportunities(cid: str):
        get_or_404(cid)
        svc.find_opportunities(cid)
        return RedirectResponse(f"/campaigns/{cid}#kansen", status_code=303)

    @app.get("/api/campaigns/{cid}")
    def api_campaign(cid: str):
        c = get_or_404(cid)
        return JSONResponse({**c.model_dump(mode="json"), "totals": c.totals})

    return app


def main() -> None:
    import uvicorn

    uvicorn.run(create_app(scheduler=True), host=os.environ.get("HOST", "127.0.0.1"),
                port=int(os.environ.get("PORT", "8000")))


if __name__ == "__main__":
    main()
