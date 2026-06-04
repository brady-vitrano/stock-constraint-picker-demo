import { spawnSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join, resolve } from "node:path";

const __dirname = dirname(fileURLToPath(import.meta.url));
const repoRoot = resolve(__dirname, "..");
const generationDir = join(repoRoot, "generation");
mkdirSync(generationDir, { recursive: true });

const started = new Date();
const logLines = [];

function log(line) {
  const stamped = `[${new Date().toISOString()}] ${line}`;
  logLines.push(stamped);
  console.log(stamped);
}

function run(command, args) {
  log(`$ ${command} ${args.join(" ")}`);
  const result = spawnSync(command, args, {
    cwd: repoRoot,
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"]
  });
  if (result.stdout.trim()) {
    log(result.stdout.trim());
  }
  if (result.stderr.trim()) {
    log(result.stderr.trim());
  }
  if (result.status !== 0) {
    throw new Error(`${command} ${args.join(" ")} exited with ${result.status}`);
  }
}

async function waitForHealth() {
  const deadline = Date.now() + 90_000;
  while (Date.now() < deadline) {
    try {
      const response = await fetch("http://127.0.0.1:8097/health");
      if (response.ok) {
        const body = await response.json();
        log(`health ${JSON.stringify(body)}`);
        return;
      }
    } catch {
      // keep polling until the container health endpoint is ready
    }
    await new Promise((resolveDelay) => setTimeout(resolveDelay, 1500));
  }
  throw new Error("service did not become healthy within 90 seconds");
}

function assertCondition(condition, message) {
  if (!condition) {
    throw new Error(message);
  }
}

try {
  const buildArgs = ["compose", "build"];
  if (process.env.PROOF_NO_CACHE === "1") {
    buildArgs.push("--no-cache");
  }
  run("docker", ["compose", "down", "--remove-orphans"]);
  run("docker", buildArgs);
  run("docker", ["compose", "up", "-d"]);
  await waitForHealth();

  const request = {
    budgetCents: 5_000_000,
    minPositions: 4,
    maxPositions: 6,
    minInvestedPercent: 90,
    maxWeightedRiskBps: 3100,
    maxWeightedBetaBps: 10800,
    minWeightedDividendBps: 130,
    minWeightedEsgScore: 82,
    riskPenaltyBps: 16,
    sectorCaps: [
      { sector: "Infrastructure", maxPercent: 34 },
      { sector: "Health", maxPercent: 30 },
      { sector: "Finance", maxPercent: 28 },
      { sector: "Energy", maxPercent: 28 },
      { sector: "Automation", maxPercent: 26 },
      { sector: "Software", maxPercent: 24 },
      { sector: "Compute", maxPercent: 24 },
      { sector: "Real Assets", maxPercent: 22 }
    ]
  };

  const response = await fetch("http://127.0.0.1:8097/optimize", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request)
  });
  const body = await response.json();
  log(`optimize status=${response.status} body=${JSON.stringify(body)}`);

  assertCondition(response.ok, "optimize endpoint returned non-2xx status");
  assertCondition(["OPTIMAL", "FEASIBLE"].includes(body.status), `unexpected solver status ${body.status}`);
  assertCondition(body.investedCents <= request.budgetCents, "budget constraint failed");
  assertCondition(
    body.investedCents >= Math.floor((request.budgetCents * request.minInvestedPercent) / 100),
    "minimum investment constraint failed"
  );
  assertCondition(body.positionCount >= request.minPositions, "minimum position constraint failed");
  assertCondition(body.positionCount <= request.maxPositions, "maximum position constraint failed");
  assertCondition(body.weightedRiskBps <= request.maxWeightedRiskBps + 0.001, "risk cap failed");
  assertCondition(body.weightedBetaBps <= request.maxWeightedBetaBps + 0.001, "beta cap failed");
  assertCondition(body.weightedDividendBps + 0.001 >= request.minWeightedDividendBps, "dividend floor failed");
  assertCondition(body.weightedEsgScore + 0.001 >= request.minWeightedEsgScore, "ESG floor failed");
  assertCondition(body.constraints.every((receipt) => receipt.passed), "a returned constraint receipt failed");
  log("proof passed: Docker-started API returned a constraint-valid portfolio");
} finally {
  try {
    run("docker", ["compose", "down", "--remove-orphans"]);
  } catch (error) {
    log(`compose down warning: ${error.message}`);
  }
  const ended = new Date();
  const timing = {
    startedAtUtc: started.toISOString(),
    endedAtUtc: ended.toISOString(),
    elapsedSeconds: Number(((ended.getTime() - started.getTime()) / 1000).toFixed(3)),
    commands: [
      "docker compose down --remove-orphans",
      "docker compose build",
      "docker compose up -d",
      "GET http://127.0.0.1:8097/health",
      "POST http://127.0.0.1:8097/optimize",
      "docker compose down --remove-orphans"
    ]
  };
  writeFileSync(join(generationDir, "docker-optimization-proof.log"), `${logLines.join("\n")}\n`);
  writeFileSync(join(generationDir, "docker-optimization-proof-timing.json"), `${JSON.stringify(timing, null, 2)}\n`);
}
