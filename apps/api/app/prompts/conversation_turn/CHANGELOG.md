# conversation_turn

## v1 — 2026-12-19
First version (Phase 10). Reply adapted to the CEFR level, feedback on the last learner message
only, usage of the target notions (bridge DEC-028), new expressions, situation progress, safety
flag. Score, SRS grades and notions are computed by the backend.

### v1 (schema-only change) — 2026-12-19
`reply` accepts up to 6000 characters: an over-long reply is trimmed by the backend instead of
failing validation (security review: failing calls must not become free calls).
