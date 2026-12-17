const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const { randomBytes } = require("node:crypto");
const { once } = require("node:events");
const { mkdtemp, rm } = require("node:fs/promises");
const net = require("node:net");
const os = require("node:os");
const path = require("node:path");
const { setTimeout: delay } = require("node:timers/promises");

const frontend = path.resolve(__dirname, "..");
const repository = path.dirname(frontend);
const snapshot = "/api/v1/incidents/phase-b-evidence/snapshot";

async function availablePort() {
  const server = net.createServer();
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const { port } = server.address();
  server.close();
  await once(server, "close");
  return port;
}

function start(command, args, cwd, extraEnv) {
  const child = spawn(command, args, {
    cwd, windowsHide: true, stdio: ["pipe", "inherit", "inherit"], env: { ...process.env, ...extraEnv },
  });
  child.on("error", (error) => console.error(error.message));
  return child;
}

async function stop(child, signalViaStdin = false) {
  if (!child?.pid || child.exitCode !== null || child.signalCode !== null) return;
  const exited = once(child, "exit");
  if (signalViaStdin) {
    child.stdin.end();
  } else {
    child.kill();
  }
  const timeout = new AbortController();
  try {
    await Promise.race([
      exited,
      delay(5000, undefined, { signal: timeout.signal }).then(() => {
        child.kill();
        throw new Error(`Fixture process ${child.pid} did not stop promptly`);
      }),
    ]);
  } finally {
    timeout.abort();
  }
}

async function waitForResponse(url, child) {
  for (let attempt = 0; attempt < 120; attempt++) {
    if (!child.pid || child.exitCode !== null || child.signalCode !== null) break;
    const response = await fetch(url, { signal: AbortSignal.timeout(1000) }).catch(() => null);
    if (response && [200, 401].includes(response.status)) {
      await response.body?.cancel();
      return;
    }
    await delay(250);
  }
  throw new Error(`Fixture server did not return 200 or 401 at ${url}`);
}

async function main() {
  const { chromium } = require(process.env.PHASE_B_PLAYWRIGHT || "playwright");
  const temp = await mkdtemp(path.join(os.tmpdir(), "perimeter-browser-"));
  const password = randomBytes(18).toString("base64url");
  let backend, preview, browser;
  try {
    const backendPort = await availablePort();
    backend = start(process.env.PHASE_B_PYTHON || "python", [
      "tests/fixtures/phase_b/serve_browser_fixture.py", temp, String(backendPort),
    ], repository, { PHASE_B_FIXTURE_PASSWORD: password, YOLO_CONFIG_DIR: temp });
    const apiOrigin = `http://127.0.0.1:${backendPort}`;
    await waitForResponse(apiOrigin + snapshot, backend);

    const previewPort = await availablePort();
    const dist = process.env.PHASE_B_FRONTEND_DIST || "dist";
    preview = start(process.execPath, [
      "node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1",
      "--port", String(previewPort), "--strictPort", "--outDir", dist,
    ], frontend, { PERIMETER_API_ORIGIN: apiOrigin });
    const origin = `http://127.0.0.1:${previewPort}`;
    await waitForResponse(origin, preview);

    browser = await chromium.launch({ channel: process.env.PHASE_B_BROWSER_CHANNEL });
    const page = await browser.newPage();
    const heartbeat = page.waitForEvent("websocket", {
      predicate: (socket) => socket.url() === `ws://127.0.0.1:${previewPort}/api/v1/ws/telemetry`,
      timeout: 20000,
    }).then((socket) => socket.waitForEvent("framereceived", {
      predicate: ({ payload }) => String(payload).includes("TELEMETRY_HEARTBEAT"),
      timeout: 10000,
    }));
    // Attach a rejection handler immediately while the sign-in actions are running.
    void heartbeat.catch(() => {});

    await page.goto(origin);
    assert.equal((await page.request.get(origin + snapshot)).status(), 401);
    await page.getByLabel("Username").fill("fixture-viewer");
    await page.getByLabel("Password").fill(password);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page.getByRole("button", { name: "Sign out" }).waitFor();
    await heartbeat;

    await page.getByRole("button", { name: /^Incidents/ }).first().click();
    await page.getByRole("heading", { name: "Incident History" }).waitFor();
    await page.getByRole("row").filter({ hasText: "CI SYNTHETIC EVIDENCE" }).waitFor();
    const allowed = await page.request.get(origin + snapshot);
    assert.equal(allowed.status(), 200);
    assert.match(allowed.headers()["content-type"], /^image\/jpeg/);
    assert.deepEqual((await allowed.body()).subarray(0, 2), Buffer.from([0xff, 0xd8]));
    await page.getByRole("button", { name: "Sign out" }).click();
    await page.getByRole("button", { name: "Sign in", exact: true }).waitFor();
    assert.equal((await page.request.get(origin + snapshot)).status(), 401);
    console.log("Pilot browser smoke passed: Viewer sign-in, same-origin WebSocket heartbeat, incident row, evidence 401 → 200 → 401.");
  } finally {
    await browser?.close();
    await Promise.all([stop(preview), stop(backend, true)]);
    await rm(temp, { recursive: true, force: true, maxRetries: 3 });
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
