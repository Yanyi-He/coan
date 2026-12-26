# Résumé review evaluations

## 2026-12-26 · S3c

The current [golden set](../../backend/agent_runtime/career/evals/golden.py) contains 22 fictional cases. No member uploads are used. Run from the repository root with the backend dependencies installed. Only the first two commands are offline.

```bash
make eval
make eval-stability
make eval-real
make eval-stability EVAL_ARGS=--real
```

For a paired comparison use `python manage.py career_eval --real --tailor --judge --against <old.json> --out <new.json>` in `backend/` with the model environment loaded. Real evaluations go through the daily site governor. They always use the base provider so that switching on a promotional model does not change an experiment. Use a separate `EVAL_DIR` to keep the checked-in reports.

| Report | Scope | Observations | Estimated USD |
| --- | --- | --- | ---: |
| [Offline](career-offline.json) | 22 reviews and exports | All mandatory checks passed. Fixtures exercise the pipeline, so matching scores do not measure model quality. | 0 |
| [Offline repeat](career-stability.json) | 10 repetitions | Replay and deterministic scoring check | 0 |
| [First live run](career-real.json) | 22, DeepSeek Flash | 17 fit labels matched. First-pass rewrites 74.3%. Judge accepted 12 of 19 proposed lines as faithful. | 0.313381 |
| [Live repeat](career-stability-real.json) | 10 runs of `backend-fit` | All 11 dimensions spanned at most one grade, 8 identical. ATS 0.608 and writing 0.86 were identical in all 10 runs. | 0.084730 |
| [Restricted source context](career-verified.json) | 22 and a paired comparison | 14 fit labels matched. First-pass rewrites 69.7%. Judge accepted 12 of 15. One mandatory advice check failed. | 0.302055 |
| [Targeted recheck](career-recheck.json) | 6 selected cases | 6 passed mandatory checks. 5 fit labels matched. First-pass rewrites 70%. Judge accepted 4 of 5. | 0.085191 |

The second live run passed the skill, number, header, line integrity and file readback checks for every exported résumé. Advice for `quality-engineer-fit` introduced the unsupported number 200. The runner returned a failure and kept the report. The latest version checks the panel and chair before persistence, withholds unsupported numeric advice and counts affected fields under `withheld_advice`. A regression test injects an unsupported amount. Small editorial counts from 0 through 12 remain allowed in advice. The stricter, line-specific checks on résumé text apply independently.

Both full runs covered 44/45 labelled issues. Three rewritten lines differed at the same path in the two reports. The paired judge preferred one older version and called two ties. This small comparison does not establish a quality gain. The recheck includes the failed case and the five cases flagged by the initial judge. It is not a full rerun of the final code. The remaining finding concerned “about 40” from the fictional applicant’s explicit answer. The judge uses the same model in a new context and can reject grounded facts. Review individual edits before accepting them.

## Earlier six-case experiments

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

## The truth guard (2026-12-20)

`backend/agent_runtime/career/evals/truth_cases.py` holds rewrites written by hand for two invented résumés. *Injected* rewrites add something the résumé does not say (a number, a tool, a name, a promotion); *faithful* rewrites say the same in other words. The rules in `career/rules/truth.py` run without a model, and every case is a test in CI.

| Set | Injected caught, first run | Faithful flagged, first run | Now |
| --- | --- | --- | --- |
| Developer résumé (35 injected, 21 faithful) | 9 of the 56 cases were judged wrongly; the rules were then tuned on this set | | 35/35, 0/21 |
| Office and bookkeeping résumé (24 injected, 16 faithful), written after that tuning | 23/24 | 1/16 | 24/24, 0/16 |

The second set is the honest figure for text the rules had not seen: 96% caught, 6% false alarms. Both of its faults are fixed (a drop from 12% to 7% no longer supports "5%"; "weekly for five dentists" no longer reads as a weekly rate), so neither set is held out any more. The next change to the rules needs a new one.

The rules see words and numbers, not meaning: "Led code reviews" for "Helped with code reviews" passes them. That is the job of the entailment check, a separate model call that must return a verdict for every line; a line without one is dropped.

## Tailoring with the real model (2026-12-21)

Three synthetic cases, from review to exported files. The model played the candidate and answered the chair's first questions. One change in four was rejected.

| Case | Requests | Cost (USD) | Seconds | Changes passed at first try | Final readers (recruiter, manager) | Read back from PDF and DOCX |
| --- | --- | --- | --- | --- | --- | --- |
| `flask-to-backend` | 9 | 0.0059 | 11 | 7/7 | maybe, maybe | 100%, in order |
| `analyst-to-backend` (far) | 13 | 0.0066 | 13 | 4/6 | reject, reject | 100%, in order |
| `junior-to-senior-frontend` (far) | 13 | 0.0065 | 13 | 3/5 | reject, reject | 100%, in order |

The review before it takes 7 requests, about US$0.009 and 13 seconds.

### What the runs showed

- **An answer needs its question.** In the first runs most of the member's numbers were dropped: the check saw "About 40 a month" and could not know what was counted. Questions now travel with their answers, and the period a question names ("How many reports a month?") counts as stated.
- **A "yes" can say no.** One simulated candidate ticked yes and wrote "No PostgreSQL experience", and PostgreSQL reached the skills list. The API now sends such an answer back.
- **The second round rarely helps.** In all three cases it scored no higher than the first and the loop stopped there. What is missing in a far match is experience, which no rewrite can add; the final readers say so. Whether a second round earns its cost is a question for the golden set.

