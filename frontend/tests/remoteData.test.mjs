import test from "node:test";
import assert from "node:assert/strict";
import { remoteDataValue, settleRemoteData } from "../src/utils/remoteData.ts";

test("successful results retain payload and update time", () => {
  const result = settleRemoteData(
    { status: "loading" },
    { ok: true, data: [{ id: "a" }], updatedAt: 1000 }
  );
  assert.deepEqual(result, { status: "success", data: [{ id: "a" }], updatedAt: 1000 });
});

test("a successful empty response is distinct from a request error", () => {
  const result = settleRemoteData(
    { status: "loading" },
    { ok: true, data: [], updatedAt: 2000 },
    (items) => items.length === 0
  );
  assert.deepEqual(result, { status: "empty", data: [], updatedAt: 2000 });
  assert.equal(remoteDataValue(result)?.length, 0);
});

test("initial failures have no data and are not converted into empty results", () => {
  const result = settleRemoteData({ status: "loading" }, { ok: false, error: "HTTP 503" });
  assert.deepEqual(result, { status: "error", error: "HTTP 503" });
  assert.equal(remoteDataValue(result), null);
});

test("refresh failures retain last good data with a visible stale state", () => {
  const previous = { status: "success", data: [1, 2], updatedAt: 3000 };
  const result = settleRemoteData(previous, { ok: false, error: "timed out" });
  assert.deepEqual(result, { status: "stale", data: [1, 2], updatedAt: 3000, error: "timed out" });
});

test("recovery replaces stale data and timestamp", () => {
  const previous = { status: "stale", data: [1], updatedAt: 3000, error: "offline" };
  const result = settleRemoteData(previous, { ok: true, data: [2], updatedAt: 4000 });
  assert.deepEqual(result, { status: "success", data: [2], updatedAt: 4000 });
});
