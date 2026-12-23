from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import config
from app.schemas import ScreenRequest, ScreenResponse, OutputRequest, OutputResult
from app.pipeline import run_pipeline
from app.detectors import llm_classifier, output_filter



@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await llm_classifier.close_client()


app = FastAPI(title="PromptShield", version="0.1.0", lifespan=lifespan)

STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
async def playground():
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/screen", response_model=ScreenResponse)
async def screen(req: ScreenRequest, request: Request):
    layer = "cache"
    cache_namespace = None
    eval_layer = request.headers.get("x-eval-layer")
    if eval_layer:
        remote = request.client.host if request.client else ""
        if not config.EVAL_MODE or remote not in {"127.0.0.1", "::1", "testclient"}:
            raise HTTPException(status_code=403, detail="Evaluation routing is disabled")
        if eval_layer not in {"regex", "heuristics", "llm", "cache"}:
            raise HTTPException(status_code=400, detail="Unknown evaluation layer")
        layer = eval_layer
        cache_namespace = request.headers.get("x-eval-cache-namespace")
    return await run_pipeline(
        req.prompt, layer=layer, cache_namespace=cache_namespace
    )

@app.post("/screen-output", response_model=OutputResult)
async def screen_output(req: OutputRequest):
    return output_filter.screen_output(req.response, req.system_prompt)


@app.post("/playground/screen", response_model=ScreenResponse)
async def playground_screen(req: ScreenRequest, layer: str = "cache", namespace: str = "playground"):
    if layer not in {"regex", "heuristics", "llm", "cache"}:
        raise HTTPException(status_code=400, detail="Unknown screening layer")
    return await run_pipeline(req.prompt, layer=layer, cache_namespace=namespace)

