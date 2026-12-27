-- Owner-approved price for mcp_listing_audit: $2.00 per audit (amount_minor=200, USD).
-- enabled=false keeps the service unpriced at quote time (service_unpriced, 503);
-- enabling is a separate owner decision and a separate migration.
-- Rollback (only while no mcp_listing_audit quote/job rows exist):
--   DELETE FROM agent_commerce.prices WHERE service='mcp_listing_audit';
BEGIN;
INSERT INTO agent_commerce.prices(service,version,currency,amount_minor,enabled)
VALUES ('mcp_listing_audit','listing-audit-v1','USD',200,false);
COMMIT;
