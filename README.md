# Stock Constraint Picker

> **Disclaimer:** The views and opinions expressed in this repository are solely my own and do not represent the views or opinions of Amazon or its affiliates.

Educational stock-selection API backed by a real OR-Tools CP-SAT constraint model. The app chooses whole-share positions from a synthetic stock universe while satisfying budget, diversification, risk, yield, beta, ESG, and sector-cap constraints.

This is a portfolio optimization demo, not financial advice. The symbols and company names are synthetic, no live market data is used, and the app does not recommend or execute trades.

## What It Shows

- FastAPI service with `/health`, `/universe`, and `/optimize`.
- Docker Compose startup path for the generated app.
- CP-SAT integer decision variables for `shares[i]` and boolean `selected[i]`.
- Hard constraint receipts returned over HTTP for every submitted cap or floor.
- Build-time tests executed inside the Docker image.
- Proof script that starts the service with Compose, posts an optimization request, validates the response, and tears the service down.
- Small browser UI at `http://127.0.0.1:8097/`.

## Run

```bash
docker compose up --build
```

Then open `http://127.0.0.1:8097/` or call the API:

```bash
curl -s http://127.0.0.1:8097/health
```

## Verify

The proof command uses host Node only as an orchestration harness. The app runtime, tests, and endpoint proof run through Docker.

```bash
PROOF_NO_CACHE=1 node scripts/prove-docker-optimization.mjs
```

Last recorded proof:

- Command: `PROOF_NO_CACHE=1 node scripts/prove-docker-optimization.mjs`
- Started: `2026-06-04T04:14:11.638Z`
- Ended: `2026-06-04T04:15:05.673Z`
- Elapsed: `54.035` seconds
- Docker build test result: `2 passed in 0.44s`
- Health check: `{"status":"ok","solver":"ortools-cp-sat","universeSize":16,"sampleData":true}`
- Optimize result: `OPTIMAL`
- Solver wall time: `39` ms
- Returned portfolio: 5 positions, 100% invested, all 15 constraint receipts passed
- Proof log: `generation/docker-optimization-proof.log`
- Timing receipt: `generation/docker-optimization-proof-timing.json`

## Metrics

| Metric | Value |
| --- | ---: |
| Source solver plan size | 1,681 bytes |
| Synthetic universe size | 4,122 bytes |
| Generation start | `2026-06-04T04:06:19Z` |
| Generation end | `2026-06-04T04:10:52Z` |
| Generation elapsed | 273 seconds |
| Docker proof elapsed | 54.035 seconds |
| Generated file count | 18 |
| Generated LOC | 1,825 |
| Final banned-name scan | Passed |

End-to-end task timing is recorded in `generation-metrics.json` and includes repo/spec work, Docker endpoint proof, README/metrics handoff, and public-repo scan.

## Constraint Model

The optimizer creates one integer variable per stock for share count and one boolean variable per stock for portfolio membership. It maximizes a utility score based on expected return, dividend yield, ESG score, risk penalty, and beta penalty.

The submitted request can constrain:

- budget and minimum invested percentage
- minimum and maximum position count
- sector exposure caps
- maximum weighted risk
- maximum weighted beta
- minimum weighted dividend yield
- minimum weighted ESG score

The response includes holdings, weighted portfolio metrics, sector weights, and a receipt for each enforced constraint.

## Caveat

The local solver adapter surface inspected during this run is currently specialized for employee work scheduling shapes. This standalone demo therefore keeps the public claim focused on a direct OR-Tools CP-SAT model in the app repo. No source platform changes were made to force a generalized portfolio adapter.
