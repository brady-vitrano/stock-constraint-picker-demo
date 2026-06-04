from app.solver import OptimizationRequest, optimize_portfolio


def test_solver_returns_portfolio_that_satisfies_constraints() -> None:
    request = OptimizationRequest.model_validate(
        {
            "budgetCents": 5_000_000,
            "minPositions": 4,
            "maxPositions": 6,
            "minInvestedPercent": 90,
            "maxWeightedRiskBps": 3100,
            "maxWeightedBetaBps": 10800,
            "minWeightedDividendBps": 130,
            "minWeightedEsgScore": 82,
            "riskPenaltyBps": 16,
            "sectorCaps": [
                {"sector": "Infrastructure", "maxPercent": 34},
                {"sector": "Health", "maxPercent": 30},
                {"sector": "Finance", "maxPercent": 28},
                {"sector": "Energy", "maxPercent": 28},
                {"sector": "Automation", "maxPercent": 26},
                {"sector": "Software", "maxPercent": 24},
                {"sector": "Compute", "maxPercent": 24},
                {"sector": "Real Assets", "maxPercent": 22},
            ],
        }
    )

    response = optimize_portfolio(request)

    assert response.status in {"OPTIMAL", "FEASIBLE"}
    assert response.invested_cents <= request.budget_cents
    assert response.invested_cents >= request.budget_cents * request.min_invested_percent // 100
    assert request.min_positions <= response.position_count <= request.max_positions
    assert response.weighted_risk_bps <= request.max_weighted_risk_bps
    assert response.weighted_beta_bps <= request.max_weighted_beta_bps
    assert response.weighted_dividend_bps >= request.min_weighted_dividend_bps
    assert response.weighted_esg_score >= request.min_weighted_esg_score
    assert all(receipt.passed for receipt in response.constraints)


def test_solver_reports_infeasible_constraints() -> None:
    request = OptimizationRequest.model_validate(
        {
            "budgetCents": 5_000_000,
            "minPositions": 8,
            "maxPositions": 8,
            "minInvestedPercent": 95,
            "maxWeightedRiskBps": 500,
            "maxWeightedBetaBps": 2000,
            "minWeightedDividendBps": 2500,
            "minWeightedEsgScore": 99,
            "sectorCaps": [
                {"sector": "Infrastructure", "maxPercent": 10},
                {"sector": "Health", "maxPercent": 10},
                {"sector": "Finance", "maxPercent": 10},
                {"sector": "Energy", "maxPercent": 10},
                {"sector": "Automation", "maxPercent": 10},
                {"sector": "Software", "maxPercent": 10},
                {"sector": "Compute", "maxPercent": 10},
                {"sector": "Real Assets", "maxPercent": 10},
            ],
        }
    )

    response = optimize_portfolio(request)

    assert response.status in {"INFEASIBLE", "UNKNOWN"}
    assert response.holdings == []

