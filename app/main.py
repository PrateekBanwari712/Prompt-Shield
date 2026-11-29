from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.schemas import ScreenRequest, ScreenResponse
from app.pipeline import run_pipeline
from app.detectors import llm_classifier


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await llm_classifier.close_client()


app = FastAPI(title="PromptShield", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/screen", response_model=ScreenResponse)
async def screen(req: ScreenRequest):
    return await run_pipeline(req.prompt)

