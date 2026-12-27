## 2026-12-27 — M7 policy-year rules
- Added admission-date rule versioning: pre-2027-01-01 claims retain legacy behavior; claims admitted on/after the cutoff use the 2027 rules.
- Added deterministic day-care classification from discharge-summary wording or same-day admission/discharge. Day-care skips only room-rent capping and proportionate deduction; other policy checks remain active.
- Added 15% non-network co-pay on top of age co-pay, capped at 30%, after other deductions.
- Added `claim_type` and `rules_version` to decisions, officer workbench display and a hospital-network status control with audit logging and recalculation.
- Kept the evaluator request fields unchanged. Reassigned `network` to hospital network status and separated remote URL retrieval behind `ENABLE_EVAL_URL_DOWNLOADS`.
- Added M7 unit tests and five synthetic evaluation cases; the full test suite passed (22 tests). Synthetic before/after figures are recorded in README.md.