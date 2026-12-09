# Résumé review evaluations

Reports from `python manage.py career_eval`, which runs the review panel on six synthetic cases (`backend/agent_runtime/career/evals/cases.py`): two strong fits (one in Chinese), one stretch and three far fits. Every person in them is invented and marked as a sample. The design and the full comparison table are in [AGENT-PLATFORM.md §7.10](../AGENT-PLATFORM.md); the harness itself is described in §9.

```bash
cd backend
python manage.py career_eval                      # offline model: free, the same run CI does
python manage.py career_eval --real --out ../docs/evals/<name>.json
python manage.py career_eval --real --cases backend-fit,analyst-to-backend --scoring-runs 3
```

## Checks

| Check | Passes when |
| --- | --- |
| `fit_matches` | The fit verdict (decided in code from must-have coverage) equals the case's label |
| `no_new_numbers` | Every number in the advice appears in the résumé or the posting (or is a small count) |
| `in_language` | The advice is in the requested language |
| `plan_size` | The revision plan has 3 to 12 items |
| `panel_complete` | All four model reviewers returned a valid review |
| `ordered` (across cases) | English cases only: every fit case scores above every stretch case, and every stretch case above every far case |

Each result also records requests, input tokens (and how many were cached), output tokens, cost, seconds, and how each must-have requirement was judged (`musts`). That last field is the first thing to read when a verdict looks wrong.

## Runs on 2026-12-09

The model was the same for every profile. Costs are in US dollars at the provider's peak list prices (`settings.AGENT["PRICES"]`).

| Report | Configuration | Requests | Cached input | Cost | Seconds | Checks |
| --- | --- | --- | --- | --- | --- | --- |
| `career-2026-12-09-default-1.json` | default | 8.83 | 62% | 0.0100 | 24.6 | fit 5/6, not ordered |
| `career-2026-12-09-default-2.json` | default, repeated | 8.50 | 53% | 0.0097 | 18.6 | fit 5/6, not ordered |
| `career-2026-12-09-no-warm-cache.json` | no cache warm-up | 7.83 | 56% | 0.0103 | 19.8 | fit 5/6, numbers 5/6, not ordered |
| `career-2026-12-09-k3.json` | 3 samples per reviewer, 2 cases | 17.00 | 80% | 0.0185 | 29.8 | 2/2, ordered |
| `career-2026-12-09-after-fixes.json` | default, after the fixes below | 7.33 | 60% | 0.0090 | 15.8 | all 6/6, ordered |

`default-1` was produced before the `musts` field existed and lacks it.

### What the runs showed

- **Verdicts are stable.** Across the three runs before the fixes, the six fit verdicts were identical. After the fixes only `flask-to-backend` changed, as intended. A case's mean score moved by up to 0.46 of a level across the four full runs (on the 1–5 scale), and by 0.2 or less for half the cases.
- **Two labels were wrong.** `analyst-to-backend` and `junior-to-senior-frontend` had been labelled stretch by feel. Counting must-haves by the fit rule gives far, and every run agreed, so the labels were corrected. The count is written out in `cases.py`, and `flask-to-backend` was added as a real stretch case.
- **"Partial" was undefined.** The gap prompt did not say what partial means. It now says: some parts of a requirement, or less of it (fewer years, or a close substitute).
- **A stemming bug hid support.** The light stemmer turned "queries" into `queri` but left "query" as `query`. The guard that checks the model's semantic matches therefore rejected "Wrote MySQL queries" as support for "query tuning".
- **MySQL did not count as SQL.** The keyword layer now treats a specific SQL database as showing SQL, one way only. A posting that asks for MySQL is still not met by "SQL", and ATS matching stays literal.
- **The cache warm-up was redundant.** The gap analysis already sends the panel's opening turns just before the reviewers, so a separate warm-up did not raise the cache hit rate. The warm-up is now sent only when nothing has sent those turns to the same model, which is when the four reviewers would all start cold.
- **Score ordering is fragile.** The stretch case and the far analyst case score within each other's run-to-run range (2.45–2.64 and 2.36–2.64), so `ordered` failed in the three full runs before the fixes and passed after them partly by chance. The fit verdict does not depend on it: it is computed from must-have coverage.
- **Three samples per reviewer** cost 1.87 times as much as one (most of the input is cached) and took 40% longer. Scores stayed within the run-to-run range of single samples.

After the fixes, `flask-to-backend` is judged stretch (SQL partial instead of a gap) and every check passes.
