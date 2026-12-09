from agent_runtime.career.evals.cases import CASES, Case
from agent_runtime.career.evals.run import CaseResult, _checks, evaluate, ordered
from agent_runtime.llm import OfflineLLM


def test_the_harness_runs_every_case_offline():
    offline = OfflineLLM()
    report = evaluate(lambda profile: offline)
    assert report["cases"] == len(CASES) and report["succeeded"] == len(CASES)
    assert set(report["checks"]) == {"fit_matches", "no_new_numbers", "in_language", "plan_size", "panel_complete"}
    assert all(r["requests"] == 0 for r in report["results"])  # offline clients are not metered


def test_made_up_numbers_and_wrong_language_are_caught():
    case = Case("c", "- Built APIs serving 2 million requests", "Python developer", "fit")
    artifacts = {
        "fit": {"verdict": "fit"},
        "chair": {"summary": "Say you cut costs by 35%.", "items": [{"rationale": "x"}] * 3},
        "panel": {"reviews": [{"role": r, "findings": []} for r in ("hr", "hm", "coach", "peer")]},
    }
    checks = _checks(case, artifacts, "fit")
    assert checks["no_new_numbers"] is False  # 35 is not in the résumé or the posting
    assert checks["in_language"] is True
    zh = _checks(Case("c", case.resume, case.jd, "fit", lang="zh"), artifacts, "fit")
    assert zh["in_language"] is False


def result(label, score):
    return CaseResult("c", "en", label, label, "succeeded", score, 0, 0, 0, 0, 0.0, 0.0)


def test_scores_must_follow_the_fit_labels():
    assert ordered([result("fit", 4.1), result("stretch", 3.2), result("far", 2.0)])
    assert not ordered([result("fit", 3.0), result("stretch", 3.2)])
