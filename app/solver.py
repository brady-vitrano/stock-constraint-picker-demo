from __future__ import annotations

import json
import os
import time
from collections import defaultdict
from pathlib import Path
from typing import Literal

from ortools.sat.python import cp_model
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StockCandidate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    symbol: str = Field(min_length=2, max_length=8)
    name: str = Field(min_length=1)
    sector: str = Field(min_length=1)
    price_cents: int = Field(alias="priceCents", gt=0)
    expected_return_bps: int = Field(alias="expectedReturnBps", ge=-5000, le=5000)
    risk_bps: int = Field(alias="riskBps", ge=0, le=10000)
    dividend_bps: int = Field(alias="dividendBps", ge=0, le=3000)
    beta_bps: int = Field(alias="betaBps", ge=0, le=30000)
    esg_score: int = Field(alias="esgScore", ge=0, le=100)
    max_shares: int = Field(alias="maxShares", ge=1, le=10000)


class SectorCap(BaseModel):
    sector: str = Field(min_length=1)
    max_percent: int = Field(alias="maxPercent", ge=1, le=100)


class OptimizationRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    budget_cents: int = Field(alias="budgetCents", ge=10_000, le=100_000_000)
    min_positions: int = Field(alias="minPositions", ge=1, le=25, default=4)
    max_positions: int = Field(alias="maxPositions", ge=1, le=25, default=6)
    min_invested_percent: int = Field(alias="minInvestedPercent", ge=1, le=100, default=85)
    max_weighted_risk_bps: int = Field(alias="maxWeightedRiskBps", ge=0, le=10000, default=3300)
    max_weighted_beta_bps: int = Field(alias="maxWeightedBetaBps", ge=0, le=30000, default=11500)
    min_weighted_dividend_bps: int = Field(alias="minWeightedDividendBps", ge=0, le=3000, default=120)
    min_weighted_esg_score: int = Field(alias="minWeightedEsgScore", ge=0, le=100, default=80)
    risk_penalty_bps: int = Field(alias="riskPenaltyBps", ge=0, le=100, default=16)
    sector_caps: list[SectorCap] = Field(alias="sectorCaps", default_factory=list)
    universe: list[StockCandidate] | None = None
    max_solver_seconds: float = Field(alias="maxSolverSeconds", gt=0, le=15, default=2.0)

    @model_validator(mode="after")
    def check_position_range(self) -> OptimizationRequest:
        if self.min_positions > self.max_positions:
            raise ValueError("minPositions must be less than or equal to maxPositions")
        return self


class Holding(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    symbol: str
    name: str
    sector: str
    shares: int
    price_cents: int = Field(alias="priceCents")
    market_value_cents: int = Field(alias="marketValueCents")
    portfolio_weight_percent: float = Field(alias="portfolioWeightPercent")
    expected_return_bps: int = Field(alias="expectedReturnBps")
    risk_bps: int = Field(alias="riskBps")
    dividend_bps: int = Field(alias="dividendBps")
    beta_bps: int = Field(alias="betaBps")
    esg_score: int = Field(alias="esgScore")


class ConstraintReceipt(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str
    passed: bool
    actual: float | int | str
    limit: float | int | str


class OptimizationResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    status: Literal["OPTIMAL", "FEASIBLE", "INFEASIBLE", "UNKNOWN"]
    objective_value: float = Field(alias="objectiveValue")
    solver_wall_ms: int = Field(alias="solverWallMs")
    budget_cents: int = Field(alias="budgetCents")
    invested_cents: int = Field(alias="investedCents")
    cash_remaining_cents: int = Field(alias="cashRemainingCents")
    position_count: int = Field(alias="positionCount")
    weighted_expected_return_bps: float = Field(alias="weightedExpectedReturnBps")
    weighted_risk_bps: float = Field(alias="weightedRiskBps")
    weighted_dividend_bps: float = Field(alias="weightedDividendBps")
    weighted_beta_bps: float = Field(alias="weightedBetaBps")
    weighted_esg_score: float = Field(alias="weightedEsgScore")
    sector_weights_percent: dict[str, float] = Field(alias="sectorWeightsPercent")
    holdings: list[Holding]
    constraints: list[ConstraintReceipt]
    explanation: str


def load_default_universe() -> list[StockCandidate]:
    path = Path(__file__).with_name("sample_universe.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    return [StockCandidate.model_validate(item) for item in data]


def optimize_portfolio(request: OptimizationRequest) -> OptimizationResponse:
    universe = request.universe or load_default_universe()
    if not universe:
        return _empty_response(request, "INFEASIBLE", "No candidates were supplied.")

    model = cp_model.CpModel()
    shares: list[cp_model.IntVar] = []
    selected: list[cp_model.IntVar] = []

    for stock in universe:
        affordable_shares = request.budget_cents // stock.price_cents
        upper_bound = max(0, min(stock.max_shares, affordable_shares))
        share_var = model.NewIntVar(0, upper_bound, f"{stock.symbol}_shares")
        selected_var = model.NewBoolVar(f"{stock.symbol}_selected")
        model.Add(share_var <= upper_bound * selected_var)
        model.Add(share_var >= selected_var)
        shares.append(share_var)
        selected.append(selected_var)

    costs = [stock.price_cents * share for stock, share in zip(universe, shares)]
    total_cost = sum(costs)
    total_positions = sum(selected)

    model.Add(total_cost <= request.budget_cents)
    model.Add(total_cost >= request.budget_cents * request.min_invested_percent // 100)
    model.Add(total_positions >= request.min_positions)
    model.Add(total_positions <= request.max_positions)

    for cap in request.sector_caps:
        sector_cost = sum(
            stock.price_cents * share
            for stock, share in zip(universe, shares)
            if stock.sector == cap.sector
        )
        model.Add(sector_cost <= request.budget_cents * cap.max_percent // 100)

    model.Add(
        sum(stock.risk_bps * stock.price_cents * share for stock, share in zip(universe, shares))
        <= request.max_weighted_risk_bps * total_cost
    )
    model.Add(
        sum(stock.beta_bps * stock.price_cents * share for stock, share in zip(universe, shares))
        <= request.max_weighted_beta_bps * total_cost
    )
    model.Add(
        sum(stock.dividend_bps * stock.price_cents * share for stock, share in zip(universe, shares))
        >= request.min_weighted_dividend_bps * total_cost
    )
    model.Add(
        sum(stock.esg_score * stock.price_cents * share for stock, share in zip(universe, shares))
        >= request.min_weighted_esg_score * total_cost
    )

    objective_terms = []
    for stock, share in zip(universe, shares):
        beta_excess = max(0, stock.beta_bps - 10_000)
        utility_per_cent = (
            stock.expected_return_bps * 100
            + stock.dividend_bps * 25
            - stock.risk_bps * request.risk_penalty_bps
            + stock.esg_score * 40
            - beta_excess * 4
        )
        objective_terms.append(stock.price_cents * utility_per_cent * share)
    model.Maximize(sum(objective_terms))

    solver = cp_model.CpSolver()
    configured_default = float(os.getenv("SOLVER_MAX_SECONDS", "2.0"))
    solver.parameters.max_time_in_seconds = min(request.max_solver_seconds, configured_default)
    solver.parameters.num_search_workers = 8

    started = time.perf_counter()
    status_code = solver.Solve(model)
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    status = _status_name(status_code)

    if status not in {"OPTIMAL", "FEASIBLE"}:
        return _empty_response(
            request,
            status,
            "No portfolio satisfied the submitted budget, diversification, risk, yield, beta, ESG, and sector constraints.",
            elapsed_ms,
        )

    return _build_response(request, universe, shares, solver, status, elapsed_ms)


def _build_response(
    request: OptimizationRequest,
    universe: list[StockCandidate],
    shares: list[cp_model.IntVar],
    solver: cp_model.CpSolver,
    status: str,
    elapsed_ms: int,
) -> OptimizationResponse:
    selected_holdings: list[Holding] = []
    invested = 0
    sector_values: dict[str, int] = defaultdict(int)
    weighted_expected = 0
    weighted_risk = 0
    weighted_dividend = 0
    weighted_beta = 0
    weighted_esg = 0

    for stock, share_var in zip(universe, shares):
        share_count = int(solver.Value(share_var))
        if share_count == 0:
            continue
        value = stock.price_cents * share_count
        invested += value
        sector_values[stock.sector] += value
        weighted_expected += stock.expected_return_bps * value
        weighted_risk += stock.risk_bps * value
        weighted_dividend += stock.dividend_bps * value
        weighted_beta += stock.beta_bps * value
        weighted_esg += stock.esg_score * value
        selected_holdings.append(
            Holding(
                symbol=stock.symbol,
                name=stock.name,
                sector=stock.sector,
                shares=share_count,
                priceCents=stock.price_cents,
                marketValueCents=value,
                portfolioWeightPercent=0.0,
                expectedReturnBps=stock.expected_return_bps,
                riskBps=stock.risk_bps,
                dividendBps=stock.dividend_bps,
                betaBps=stock.beta_bps,
                esgScore=stock.esg_score,
            )
        )

    for index, holding in enumerate(selected_holdings):
        selected_holdings[index] = holding.model_copy(
            update={
                "portfolio_weight_percent": _percent(holding.market_value_cents, invested),
            }
        )

    sector_weights = {
        sector: _percent(value, invested)
        for sector, value in sorted(sector_values.items(), key=lambda item: item[0])
    }
    weighted_expected_bps = _weighted(weighted_expected, invested)
    weighted_risk_bps = _weighted(weighted_risk, invested)
    weighted_dividend_bps = _weighted(weighted_dividend, invested)
    weighted_beta_bps = _weighted(weighted_beta, invested)
    weighted_esg_score = _weighted(weighted_esg, invested)
    constraints = _constraint_receipts(
        request,
        invested,
        len(selected_holdings),
        weighted_risk_bps,
        weighted_dividend_bps,
        weighted_beta_bps,
        weighted_esg_score,
        sector_weights,
    )

    return OptimizationResponse(
        status=status,
        objectiveValue=float(solver.ObjectiveValue()),
        solverWallMs=elapsed_ms,
        budgetCents=request.budget_cents,
        investedCents=invested,
        cashRemainingCents=request.budget_cents - invested,
        positionCount=len(selected_holdings),
        weightedExpectedReturnBps=weighted_expected_bps,
        weightedRiskBps=weighted_risk_bps,
        weightedDividendBps=weighted_dividend_bps,
        weightedBetaBps=weighted_beta_bps,
        weightedEsgScore=weighted_esg_score,
        sectorWeightsPercent=sector_weights,
        holdings=sorted(selected_holdings, key=lambda holding: holding.market_value_cents, reverse=True),
        constraints=constraints,
        explanation=(
            "Synthetic portfolio selected by a CP-SAT model from integer share variables, "
            "hard diversification constraints, and a utility objective balancing return, yield, risk, beta, and ESG score."
        ),
    )


def _constraint_receipts(
    request: OptimizationRequest,
    invested: int,
    position_count: int,
    weighted_risk_bps: float,
    weighted_dividend_bps: float,
    weighted_beta_bps: float,
    weighted_esg_score: float,
    sector_weights: dict[str, float],
) -> list[ConstraintReceipt]:
    receipts = [
        ConstraintReceipt(
            name="budget",
            passed=invested <= request.budget_cents,
            actual=invested,
            limit=request.budget_cents,
        ),
        ConstraintReceipt(
            name="minimum investment",
            passed=invested >= request.budget_cents * request.min_invested_percent // 100,
            actual=invested,
            limit=request.budget_cents * request.min_invested_percent // 100,
        ),
        ConstraintReceipt(
            name="position count",
            passed=request.min_positions <= position_count <= request.max_positions,
            actual=position_count,
            limit=f"{request.min_positions}-{request.max_positions}",
        ),
        ConstraintReceipt(
            name="weighted risk",
            passed=weighted_risk_bps <= request.max_weighted_risk_bps + 0.001,
            actual=round(weighted_risk_bps, 2),
            limit=request.max_weighted_risk_bps,
        ),
        ConstraintReceipt(
            name="weighted dividend",
            passed=weighted_dividend_bps + 0.001 >= request.min_weighted_dividend_bps,
            actual=round(weighted_dividend_bps, 2),
            limit=request.min_weighted_dividend_bps,
        ),
        ConstraintReceipt(
            name="weighted beta",
            passed=weighted_beta_bps <= request.max_weighted_beta_bps + 0.001,
            actual=round(weighted_beta_bps, 2),
            limit=request.max_weighted_beta_bps,
        ),
        ConstraintReceipt(
            name="weighted esg",
            passed=weighted_esg_score + 0.001 >= request.min_weighted_esg_score,
            actual=round(weighted_esg_score, 2),
            limit=request.min_weighted_esg_score,
        ),
    ]
    for cap in request.sector_caps:
        actual = sector_weights.get(cap.sector, 0.0)
        receipts.append(
            ConstraintReceipt(
                name=f"sector cap: {cap.sector}",
                passed=actual <= cap.max_percent + 0.001,
                actual=round(actual, 2),
                limit=cap.max_percent,
            )
        )
    return receipts


def _empty_response(
    request: OptimizationRequest,
    status: str,
    explanation: str,
    elapsed_ms: int = 0,
) -> OptimizationResponse:
    return OptimizationResponse(
        status=status,
        objectiveValue=0,
        solverWallMs=elapsed_ms,
        budgetCents=request.budget_cents,
        investedCents=0,
        cashRemainingCents=request.budget_cents,
        positionCount=0,
        weightedExpectedReturnBps=0,
        weightedRiskBps=0,
        weightedDividendBps=0,
        weightedBetaBps=0,
        weightedEsgScore=0,
        sectorWeightsPercent={},
        holdings=[],
        constraints=[
            ConstraintReceipt(name="feasibility", passed=False, actual=status, limit="OPTIMAL or FEASIBLE")
        ],
        explanation=explanation,
    )


def _status_name(status_code: int) -> str:
    if status_code == cp_model.OPTIMAL:
        return "OPTIMAL"
    if status_code == cp_model.FEASIBLE:
        return "FEASIBLE"
    if status_code == cp_model.INFEASIBLE:
        return "INFEASIBLE"
    return "UNKNOWN"


def _weighted(weighted_total: int, invested: int) -> float:
    if invested <= 0:
        return 0.0
    return round(weighted_total / invested, 2)


def _percent(value: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round(value * 100 / total, 2)

