import assert from "node:assert/strict";
import test from "node:test";
import { cameraStatusFromHealth } from "../src/hooks/cameraHealth.ts";

test("only an active streaming worker reports online", () => {
  assert.equal(cameraStatusFromHealth({ is_running: true, worker_status: "streaming" }), "ONLINE");
  assert.equal(cameraStatusFromHealth({ is_running: false, worker_status: "STREAMING" }), "STANDBY");
  assert.equal(cameraStatusFromHealth({ status: "ONLINE", is_running: true }), "STANDBY");
});

test("reported fault states are preserved when the worker is not streaming", () => {
  for (const status of ["OFFLINE", "DEGRADED", "TAMPER_DETECTED"]) {
    assert.equal(cameraStatusFromHealth({ status: status.toLowerCase() }), status);
  }
  assert.equal(cameraStatusFromHealth({}), "STANDBY");
});
