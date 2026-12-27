-- Admits the service NAME mcp_listing_audit to agent_commerce.prices only.
-- No price row is inserted: until a separate owner-approved price decision the
-- service stays unpriced and quotes fail closed with service_unpriced (503).
-- Existing rows already satisfy the widened CHECK, so this cannot fail on data.
-- Rollback (only while no mcp_listing_audit price/quote/job rows exist):
--   restore the original three-service CHECK on prices.service.
BEGIN;
ALTER TABLE agent_commerce.prices DROP CONSTRAINT IF EXISTS prices_service_check;
ALTER TABLE agent_commerce.prices ADD CONSTRAINT prices_service_check
  CHECK(service IN ('pricing_snapshot','pricing_compare','document_extract','mcp_listing_audit'));
COMMIT;
