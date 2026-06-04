const form = document.querySelector("#optimizer-form");
const healthDot = document.querySelector("#health-dot");
const healthText = document.querySelector("#health-text");
const title = document.querySelector("#result-title");
const solverTime = document.querySelector("#solver-time");
const invested = document.querySelector("#invested");
const expectedReturn = document.querySelector("#return");
const risk = document.querySelector("#risk");
const positions = document.querySelector("#positions");
const holdingsBody = document.querySelector("#holdings-body");

const sectorCaps = [
  { sector: "Infrastructure", maxPercent: 34 },
  { sector: "Health", maxPercent: 30 },
  { sector: "Finance", maxPercent: 28 },
  { sector: "Energy", maxPercent: 28 },
  { sector: "Automation", maxPercent: 26 },
  { sector: "Software", maxPercent: 24 },
  { sector: "Compute", maxPercent: 24 },
  { sector: "Real Assets", maxPercent: 22 }
];

function dollars(cents) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0
  }).format(cents / 100);
}

function readRequest() {
  const data = new FormData(form);
  const readInt = (name) => Number.parseInt(data.get(name), 10);
  return {
    budgetCents: readInt("budgetCents"),
    minPositions: readInt("minPositions"),
    maxPositions: readInt("maxPositions"),
    maxWeightedRiskBps: readInt("maxWeightedRiskBps"),
    minWeightedDividendBps: readInt("minWeightedDividendBps"),
    maxWeightedBetaBps: readInt("maxWeightedBetaBps"),
    minWeightedEsgScore: readInt("minWeightedEsgScore"),
    minInvestedPercent: 90,
    riskPenaltyBps: 16,
    sectorCaps
  };
}

function renderResult(result) {
  title.textContent = result.status;
  solverTime.textContent = `${result.solverWallMs} ms`;
  invested.textContent = dollars(result.investedCents);
  expectedReturn.textContent = `${Math.round(result.weightedExpectedReturnBps)} bps`;
  risk.textContent = `${Math.round(result.weightedRiskBps)} bps`;
  positions.textContent = String(result.positionCount);
  if (!result.holdings.length) {
    holdingsBody.innerHTML = `<tr><td colspan="4">${result.explanation}</td></tr>`;
    return;
  }
  holdingsBody.innerHTML = result.holdings
    .map(
      (holding) => `
        <tr>
          <td><strong>${holding.symbol}</strong><br>${holding.name}</td>
          <td>${holding.sector}</td>
          <td>${holding.shares}</td>
          <td>${holding.portfolioWeightPercent.toFixed(2)}%</td>
        </tr>
      `
    )
    .join("");
}

async function checkHealth() {
  try {
    const response = await fetch("/health");
    const body = await response.json();
    healthDot.classList.add("ok");
    healthText.textContent = `${body.solver} ready`;
  } catch {
    healthDot.classList.remove("ok");
    healthText.textContent = "offline";
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  title.textContent = "Solving";
  const response = await fetch("/optimize", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(readRequest())
  });
  renderResult(await response.json());
});

checkHealth();

