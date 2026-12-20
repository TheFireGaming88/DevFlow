-- Keyword index over research bundles so later requests in the same project can
-- find earlier research (spec 5.4 precedence 6, CTX-002). Filled on insert; the
-- existing bundles are indexed here.
CREATE VIRTUAL TABLE research_fts USING fts5(bundle_id UNINDEXED, project_id UNINDEXED, text);

INSERT INTO research_fts(bundle_id, project_id, text)
SELECT id, project_id, question || ' ' || summary || ' ' || findings_json FROM research_bundles;
