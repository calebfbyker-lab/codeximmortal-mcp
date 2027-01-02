export const proposedServices = Object.freeze([
  Object.freeze({ tool: "codex_pricing_snapshot", status: "planned", certification: "UNCERTIFIED", price: null, registered: false, wave: 1, proposedPrice: Object.freeze({ unit: "per_capture", usdMicros: 50000 }) }),
  Object.freeze({ tool: "codex_pricing_compare", status: "planned", certification: "UNCERTIFIED", price: null, registered: false, wave: 1, proposedPrice: Object.freeze({ unit: "per_comparison", usdMicros: 20000 }) }),
  Object.freeze({ tool: "codex_mcp_listing_audit", status: "planned", certification: "UNCERTIFIED", price: null, registered: false, wave: 1, proposedPrice: Object.freeze({ unit: "per_audit", usdMicros: 2000000 }) }),
  Object.freeze({ tool: "codex_rfp_signals", status: "planned", certification: "UNCERTIFIED", price: null, registered: false, wave: 2, proposedPrice: Object.freeze({ unit: "per_query", usdMicros: 100000 }) }),
  Object.freeze({ tool: "codex_funding_signals", status: "planned", certification: "UNCERTIFIED", price: null, registered: false, wave: 2, proposedPrice: Object.freeze({ unit: "per_query", usdMicros: 50000 }) }),
  Object.freeze({ tool: "codex_document_extract", status: "planned", certification: "UNCERTIFIED", price: null, registered: false, wave: 2, proposedPrice: Object.freeze({ unit: "per_document", usdMicros: 250000 }) }),
  Object.freeze({ tool: "codex_pricing_watch", status: "planned", certification: "UNCERTIFIED", price: null, registered: false, wave: 3, proposedPrice: Object.freeze({ unit: "per_page_month", usdMicros: 5000000 }) }),
  Object.freeze({ tool: "codex_intent_score", status: "planned", certification: "UNCERTIFIED", price: null, registered: false, wave: 3, proposedPrice: Object.freeze({ unit: "per_score", usdMicros: 20000 }) })
] as const);
export function assertPublicationAllowed(): never { throw new Error("service_publication_disabled"); }
