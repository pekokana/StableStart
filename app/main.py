from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from app.api.sim_api import router
from app.api.idle_api import router as idle_router
from app.api import idle_api
from app.api.breeding_api import router as breeding_router
from fastapi.responses import HTMLResponse
from app.services.query_service import (
    get_logs_service,
    get_horses_service
)
from contextlib import asynccontextmanager
from app.services.bootstrap_service import bootstrap
from app.core.templates import templates
from app.paths import resource_path

@asynccontextmanager
async def lifespan(app: FastAPI):
    # 起動時
    bootstrap()
    idle_api.start_on_boot()   # 前回動いていたら続きから自動で進む
    yield
    idle_api.stop_on_shutdown()

# APIルーターの設定
app = FastAPI(lifespan=lifespan)
app.include_router(router)
app.include_router(idle_router)
app.include_router(breeding_router)
# 静的ファイルとテンプレートの設定
app.mount("/static", StaticFiles(directory=str(resource_path("app", "web", "static"))), name="static")

# ==========================
# ページルーティング
# ==========================
@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    # return templates.TemplateResponse("index.html", {"request": request})
    return templates.TemplateResponse(request=request, name="index.html", context={})

@app.get("/horses_page", response_class=HTMLResponse)
def horses_page(request: Request):
    data = get_horses_service()
    return templates.TemplateResponse(request=request, name="horses.html", context={
        "request": request,
        "horses": data
    })

@app.get("/races_page", response_class=HTMLResponse)
def races_page(request: Request):
    return templates.TemplateResponse(request=request, name="races.html", context={"request": request})


@app.get("/results_page", response_class=HTMLResponse)
def results_page(request: Request):
    return templates.TemplateResponse(request=request, name="results.html", context={"request": request})

@app.get("/logs", response_class=HTMLResponse)
def logs(request: Request):
    data = get_logs_service()
    return templates.TemplateResponse(request=request, name="logs.html", context={
        "request": request,
        "logs": data
    })

@app.get("/observe", response_class=HTMLResponse)
def observe(request: Request):
    return templates.TemplateResponse(request=request, name="observe.html", context={})
