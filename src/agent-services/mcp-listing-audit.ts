import { canonicalJson } from "./contracts.js";

export type ListingAuditSeverity = "error" | "warning";

export interface ListingAuditFinding {
  code: string;
  severity: ListingAuditSeverity;
  message: string;
  serverPath: string | null;
  manifestPath: string | null;
}

export interface ListingAuditResult {
  auditedAt: string;
  passed: boolean;
  errorCount: number;
  warningCount: number;
  inputDigest: string;
  findings: ListingAuditFinding[];
}

const SEMVER = /^\d+\.\d+\.\d+$/;

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function requireString(value: unknown, path: string): string {
  if (typeof value !== "string" || !value.trim()) throw new Error("invalid_listing:" + path);
  return value;
}

/** Deterministic, dependency-free digest over the audited inputs so a receipt
 *  can prove which two documents produced this audit. djb2, not a hash. */
function inputDigest(serverJson: unknown, manifestJson: unknown): string {
  const material = canonicalJson([serverJson, manifestJson]);
  let digest = 5381;
  for (let index = 0; index < material.length; index++) {
    digest = ((digest * 33) + material.charCodeAt(index)) >>> 0;
  }
  return "djb2-" + digest.toString(16);
}

interface ServerListing { name: string; version: string; transportType: string; transportUrl: string }
interface ManifestTool { name: string; hasDescription: boolean; hasSchema: boolean }
interface ManifestListing {
  name: string; version: string; transportType: string; transportUrl: string;
  tools: ManifestTool[]; purchaseMode: string | null;
}

function parseServer(value: unknown): ServerListing {
  if (!isPlainObject(value)) throw new Error("invalid_server_json");
  const name = requireString(value["name"], "server.name");
  const version = requireString(value["version"], "server.version");
  const remotes = value["remotes"];
  if (!Array.isArray(remotes) || remotes.length === 0 || !isPlainObject(remotes[0])) {
    throw new Error("invalid_listing:server.remotes");
  }
  const transportType = requireString(remotes[0]["type"], "server.remotes[0].type");
  const transportUrl = requireString(remotes[0]["url"], "server.remotes[0].url");
  return { name, version, transportType, transportUrl };
}

function parseManifest(value: unknown): ManifestListing {
  if (!isPlainObject(value)) throw new Error("invalid_manifest_json");
  const server = value["server"];
  if (!isPlainObject(server)) throw new Error("invalid_listing:manifest.server");
  const name = requireString(server["name"], "manifest.server.name");
  const version = requireString(server["version"], "manifest.server.version");
  const transport = server["transport"];
  if (!isPlainObject(transport)) throw new Error("invalid_listing:manifest.server.transport");
  const transportType = requireString(transport["type"], "manifest.server.transport.type");
  const transportUrl = requireString(transport["url"], "manifest.server.transport.url");
  const rawTools = value["tools"];
  if (!Array.isArray(rawTools)) throw new Error("invalid_listing:manifest.tools");
  const tools: ManifestTool[] = [];
  for (const tool of rawTools) {
    if (!isPlainObject(tool)) throw new Error("invalid_listing:manifest.tools");
    const toolName = requireString(tool["name"], "manifest.tools[].name");
    tools.push({
      name: toolName,
      hasDescription: typeof tool["description"] === "string" && tool["description"].trim().length > 0,
      hasSchema: isPlainObject(tool["input_schema"]),
    });
  }
  let purchaseMode: string | null = null;
  const governance = value["governance"];
  if (isPlainObject(governance) && isPlainObject(governance["purchase"])
      && typeof governance["purchase"]["mode"] === "string") {
    purchaseMode = governance["purchase"]["mode"];
  }
  return { name, version, transportType, transportUrl, tools, purchaseMode };
}

/** Reverse-DNS registry names are "<authority>/<leaf>"; the leaf label is what
 *  a registry listing and an mcp-manifest are expected to share. */
function leafLabel(name: string): string {
  const slash = name.lastIndexOf("/");
  return slash >= 0 ? name.slice(slash + 1) : name;
}

/** Audit a registry server.json against an mcp-manifest.json (plus, optionally,
 *  the live tools/list result) and report drift as machine-readable findings
 *  with humanized remedies. Pure: no network, no clock unless one is passed. */
export function auditListing(serverJson: unknown, manifestJson: unknown,
                             liveTools?: readonly string[],
                             auditedAt?: string): ListingAuditResult {
  const server = parseServer(serverJson);
  const manifest = parseManifest(manifestJson);
  const findings: ListingAuditFinding[] = [];
  const add = (code: string, severity: ListingAuditSeverity, message: string,
               serverPath: string | null, manifestPath: string | null): void => {
    findings.push({ code, severity, message, serverPath, manifestPath });
  };
  if (server.version !== manifest.version) {
    add("version_drift", "error",
        "Registry version " + server.version + " does not match manifest version "
        + manifest.version + " — sync both before publishing.",
        "version", "server.version");
  } else if (!SEMVER.test(server.version)) {
    add("version_not_semver", "warning",
        "Version " + server.version + " is not strict semver (major.minor.patch).",
        "version", null);
  }
  if (server.transportUrl !== manifest.transportUrl) {
    add("transport_url_drift", "error",
        "Registry transport URL " + server.transportUrl + " does not match manifest transport URL "
        + manifest.transportUrl + " — buyers would be routed to different endpoints.",
        "remotes[0].url", "server.transport.url");
  }
  if (server.transportType !== manifest.transportType) {
    add("transport_type_drift", "error",
        "Registry transport type " + server.transportType + " does not match manifest transport type "
        + manifest.transportType + ".",
        "remotes[0].type", "server.transport.type");
  }
  if (leafLabel(server.name) !== manifest.name) {
    add("server_name_drift", "warning",
        "Registry leaf name '" + leafLabel(server.name) + "' does not match manifest server name '"
        + manifest.name + "' — align them so directory listings resolve.",
        "name", "server.name");
  }
  const seen = new Set<string>();
  for (const tool of manifest.tools) {
    if (seen.has(tool.name)) {
      add("duplicate_tool", "error",
          "Tool '" + tool.name + "' is listed more than once in the manifest.",
          null, "tools");
    }
    seen.add(tool.name);
    if (!tool.hasDescription) {
      add("tool_missing_description", "warning",
          "Tool '" + tool.name + "' has no description — agents cannot decide to call it.",
          null, "tools");
    }
    if (!tool.hasSchema) {
      add("tool_schema_invalid", "error",
          "Tool '" + tool.name + "' has no object input_schema.",
          null, "tools");
    }
  }
  if (liveTools !== undefined) {
    const served = new Set<string>(liveTools);
    for (const tool of manifest.tools) {
      if (!served.has(tool.name)) {
        add("tool_not_served", "error",
            "Manifest advertises tool '" + tool.name + "' but the live server does not serve it.",
            null, "tools");
      }
    }
    const listed = new Set<string>(manifest.tools.map(tool => tool.name));
    for (const name of liveTools) {
      if (!listed.has(name)) {
        add("tool_unlisted", "warning",
            "Live server serves tool '" + name + "' that the manifest does not list.",
            null, null);
      }
    }
  }
  if (manifest.purchaseMode !== null && manifest.purchaseMode !== "test") {
    add("purchase_mode_not_test", "error",
        "Manifest declares purchase mode '" + manifest.purchaseMode
        + "' — live money movement requires separate owner approval before publication.",
        null, "governance.purchase.mode");
  }
  const errorCount = findings.filter(finding => finding.severity === "error").length;
  const warningCount = findings.length - errorCount;
  return {
    auditedAt: auditedAt ?? new Date().toISOString(),
    passed: errorCount === 0,
    errorCount,
    warningCount,
    inputDigest: inputDigest(serverJson, manifestJson),
    findings,
  };
}
