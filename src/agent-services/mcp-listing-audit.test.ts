import { describe, it, expect } from "vitest";
import { auditListing } from "./mcp-listing-audit.js";

const serverJson = (o: { version?: string; url?: string } = {}) => ({
  name: "io.github.calebfbyker-lab/codeximmortal",
  version: o.version ?? "1.1.0",
  remotes: [{ type: "streamable-http", url: o.url ?? "https://codeximmortal-mcp.onrender.com/mcp" }],
});
const manifest = (o: { version?: string; url?: string; tools?: unknown[]; purchaseMode?: string } = {}) => ({
  server: {
    name: "codeximmortal",
    display_name: "Codex Immortal",
    version: o.version ?? "1.1.0",
    transport: { type: "streamable-http", url: o.url ?? "https://codeximmortal-mcp.onrender.com/mcp" },
  },
  tools: o.tools ?? [
    { name: "codex_catalog_list", description: "List products.", input_schema: { type: "object" } },
  ],
  governance: { purchase: { mode: o.purchaseMode ?? "test" } },
});
const codes = (result: ReturnType<typeof auditListing>) => result.findings.map(f => f.code);

describe("mcp listing audit", () => {
  it("passes an aligned listing", () => {
    const result = auditListing(serverJson(), manifest(), undefined, "2026-12-26T00:00:00.000Z");
    expect(result.passed).toBe(true);
    expect(result.findings).toEqual([]);
    expect(result.auditedAt).toBe("2026-12-26T00:00:00.000Z");
  });
  it("catches the live version drift as an error (customer zero: 1.1.0 vs 1.0.0)", () => {
    const result = auditListing(serverJson(), manifest({ version: "1.0.0" }));
    expect(result.passed).toBe(false);
    expect(codes(result)).toContain("version_drift");
    expect(result.errorCount).toBe(1);
  });
  it("catches transport URL drift as an error (customer zero: onrender.com vs mcp.codeximmortal.com)", () => {
    const result = auditListing(serverJson(), manifest({ url: "https://mcp.codeximmortal.com/mcp" }));
    expect(result.passed).toBe(false);
    expect(codes(result)).toContain("transport_url_drift");
  });
  it("flags a name mismatch only as a warning and still passes", () => {
    const result = auditListing({ ...serverJson(), name: "io.github.calebfbyker-lab/other" }, manifest());
    expect(result.passed).toBe(true);
    expect(result.warningCount).toBe(1);
    expect(codes(result)).toEqual(["server_name_drift"]);
  });
  it("rejects duplicate tool names", () => {
    const tool = { name: "codex_catalog_list", description: "List products.", input_schema: { type: "object" } };
    const result = auditListing(serverJson(), manifest({ tools: [tool, tool] }));
    expect(codes(result)).toContain("duplicate_tool");
    expect(result.passed).toBe(false);
  });
  it("flags missing description as a warning and a missing schema as an error", () => {
    const result = auditListing(serverJson(), manifest({ tools: [{ name: "codex_t" }] }));
    expect(codes(result)).toContain("tool_missing_description");
    expect(codes(result)).toContain("tool_schema_invalid");
    expect(result.passed).toBe(false);
  });
  it("cross-checks the manifest against the live tools/list result", () => {
    const listed = auditListing(serverJson(), manifest(), ["codex_catalog_list"]);
    expect(listed.passed).toBe(true);
    const drifted = auditListing(serverJson(), manifest(), ["codex_other_tool"]);
    expect(codes(drifted)).toContain("tool_not_served");
    expect(codes(drifted)).toContain("tool_unlisted");
    expect(drifted.passed).toBe(false);
  });
  it("blocks a manifest that declares live purchase mode", () => {
    const result = auditListing(serverJson(), manifest({ purchaseMode: "live" }));
    expect(codes(result)).toContain("purchase_mode_not_test");
    expect(result.passed).toBe(false);
  });
  it("warns on non-semver versions when they at least agree", () => {
    const result = auditListing(serverJson({ version: "1.1" }), manifest({ version: "1.1" }));
    expect(result.passed).toBe(true);
    expect(codes(result)).toEqual(["version_not_semver"]);
  });
  it("rejects malformed inputs", () => {
    expect(() => auditListing("nope", manifest())).toThrow("invalid_server_json");
    expect(() => auditListing(serverJson(), { server: { name: "x" } })).toThrow();
  });
  it("returns a stable input digest for identical documents", () => {
    const first = auditListing(serverJson(), manifest(), undefined, "t");
    const second = auditListing(serverJson(), manifest(), undefined, "t");
    expect(first.inputDigest).toBe(second.inputDigest);
    expect(first.inputDigest).toMatch(/^djb2-[0-9a-f]+$/);
  });
});
