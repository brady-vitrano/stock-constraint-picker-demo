from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.solver import OptimizationRequest, OptimizationResponse, load_default_universe, optimize_portfolio

app = FastAPI(
    title="Stock Constraint Picker API",
    version="1.0.0",
    summary="Educational portfolio selection API backed by a CP-SAT constraint model.",
)

STATIC_DIR = Path(__file__).with_name("static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (STATIC_DIR / "index.html").read_text(encoding="utf-8")


@app.get("/health")
def health() -> dict[str, object]:
    universe = load_default_universe()
    return {
        "status": "ok",
        "solver": "ortools-cp-sat",
        "universeSize": len(universe),
        "sampleData": True,
    }


@app.get("/universe")
def universe() -> list[dict[str, object]]:
    return [stock.model_dump(by_alias=True) for stock in load_default_universe()]


@app.post("/optimize", response_model=OptimizationResponse)
def optimize(request: OptimizationRequest) -> OptimizationResponse:
    return optimize_portfolio(request)

