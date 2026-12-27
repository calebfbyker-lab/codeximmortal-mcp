import { describe, expect, it, vi } from "vitest";
import { ApiError, invokeMcp, validateInput, type Dependencies, type Principal } from "./api.js";
import { createRequestDispatcher } from "./mcp-dispatch.js";
import { publicToolError } from "./mcp-errors.js";
import { executeService, type Providers } from "./worker.js";

const server = { name: "io.github.example/demo", version: "1.1.0", remotes: [{ type: "streamable-http", url: "https://a.example/mcp" }] };
const manifest = {
  server: { name: "demo", version: "1.0.0", transport: { type: "streamable-http", url: "https://a.example/mcp" } },
  tools: [{ name: "demo_tool", description: "Demo.", input_schema: { type: "object" } }],
  governance: { purchase: { mode: "test" } },
};
const input = { serverJson: server, manifestJson: manifest };
const key = "request_key_00001";
const principal: Principal = { buyerId: "buyer-A", clientId: "client", scopes: ["services:execute"] };

function codeOf(fn: () => unknown): string {
  try { fn(); } catch (error) { return error instanceof ApiError ? error.code : "other"; }
  return "none";
}
function fixture() {
  const submit = vi.fn(async (_p: Principal, v: Parameters<Dependencies["backend"]["submit"]>[1]) => ({ id: v.idempotencyKey, service: v.service }));
  const d: Dependencies = {
    enabled: true,
    authenticate: async () => ({ buyerId: "buyer-A", clientId: "client", scopes: ["commerce:quote", "services:execute", "jobs:read", "results:read"] }),
    consume: async () => ({ allowed: true, retryAfter: 0 }),
    backend: { quote: vi.fn(async () => ({})), submit, job: vi.fn(async () => null), result: vi.fn(async () => null) },
  };
  const fallback = vi.fn(async () => ({ catalog: true }));
  return { d, submit, fallback, dispatch: createRequestDispatcher(d, ["Authorization", "Bearer buyer-A"], fallback) };
}

describe("mcp_listing_audit dispatch wiring", () => {
  it("accepts exactly two inline listing documents", () => {
    expect(validateInput("mcp_listing_audit", input)).toEqual(input);
    for (const bad of [{}, { serverJson: server }, { ...input, extra: 1 }, { serverJson: [], manifestJson: manifest }, { serverJson: "x", manifestJson: manifest }]) {
      expect(codeOf(() => validateInput("mcp_listing_audit", bad))).not.toBe("none");
    }
  });
  it("rejects unparseable and oversized documents at admission", () => {
    expect(codeOf(() => validateInput("mcp_listing_audit", { serverJson: { name: "x" }, manifestJson: manifest }))).toBe("invalid_listing_request");
    const big = { ...server, padding: "x".repeat(16384) };
    expect(codeOf(() => validateInput("mcp_listing_audit", { serverJson: big, manifestJson: manifest }))).toBe("invalid_listing_request");
  });
  it("maps the tool through shared admission", async () => {
    const f = fixture();
    await invokeMcp(f.d, "x", "codex_mcp_listing_audit", { input, quoteId: "q" }, key);
    expect(f.submit).toHaveBeenCalledWith(expect.anything(), expect.objectContaining({ service: "mcp_listing_audit", quoteId: "q" }));
  });
  it("routes through the request dispatcher with an explicit key and never falls back", async () => {
    const f = fixture();
    await f.dispatch("codex_mcp_listing_audit", { input, quoteId: "q", idempotencyKey: key });
    expect(f.submit).toHaveBeenCalledTimes(1);
    expect(f.fallback).not.toHaveBeenCalled();
    await expect(f.dispatch("codex_mcp_listing_audit", { input, quoteId: "q" })).rejects.toBeInstanceOf(ApiError);
    expect(f.submit).toHaveBeenCalledTimes(1);
  });
  it("executes purely without touching any provider", async () => {
    const providers: Providers = { capture: vi.fn(), snapshot: vi.fn(), extract: vi.fn() };
    const result = await executeService(providers, principal, "mcp_listing_audit", input) as { passed: boolean; findings: { code: string }[] };
    expect(result.passed).toBe(false);
    expect(result.findings.map(f => f.code)).toContain("version_drift");
    expect(providers.capture).not.toHaveBeenCalled();
    expect(providers.snapshot).not.toHaveBeenCalled();
    expect(providers.extract).not.toHaveBeenCalled();
  });
  it("exposes the admission error code publicly", () => {
    expect(publicToolError(new ApiError(400, "invalid_listing_request"))).toEqual({ code: "invalid_listing_request", retryable: false });
  });
});
