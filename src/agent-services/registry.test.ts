import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { proposedServices, assertPublicationAllowed } from "./registry.js";
describe("synthetic planned registry", () => {
  it("keeps all eight planned services unpublished, unregistered and uncertified", () => {
    expect(proposedServices).toHaveLength(8);
    for (const service of proposedServices) { expect(service.status).toBe("planned"); expect(service.certification).toBe("UNCERTIFIED"); expect(service.price).toBeNull(); expect(service.registered).toBe(false); }
  });
  it("carries owner-directed pilot prices only as proposals", () => {
    for (const service of proposedServices) { expect(service.proposedPrice.usdMicros).toBeGreaterThan(0); expect(service.price).toBeNull(); }
  });
  it("does not list codex_attestation_verify, which is already registered in the manifest", () => {
    expect(proposedServices.map((service) => service.tool)).not.toContain("codex_attestation_verify");
  });
  it("refuses publication locally", () => expect(assertPublicationAllowed).toThrow("service_publication_disabled"));
  it("does not advertise proposed tool identifiers in the existing manifest", () => {
    const manifest = readFileSync(new URL("../../mcp-manifest.json", import.meta.url), "utf8");
    JSON.parse(manifest);
    for (const service of proposedServices) expect(manifest).not.toContain(service.tool);
  });
});
