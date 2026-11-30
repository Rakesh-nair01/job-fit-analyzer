from job_fit.models import Assessment, Priority, Requirement, Status
from job_fit.scoring import fit_score, knockouts


def _a(status, priority=Priority.MUST, text="req"):
    return Assessment(Requirement("R", text, priority), status)


def test_all_met_scores_100():
    assert fit_score([_a(Status.MET), _a(Status.MET, Priority.PREFERRED)]) == 100.0


def test_must_haves_count_double():
    # must met (2/2) + preferred gap (0/1) = 2/3
    assert fit_score([_a(Status.MET), _a(Status.GAP, Priority.PREFERRED)]) == 66.7


def test_partial_is_half_credit():
    assert fit_score([_a(Status.PARTIAL)]) == 50.0


def test_knockouts_are_must_have_gaps_only():
    result = knockouts([_a(Status.GAP, text="Mandarin"), _a(Status.GAP, Priority.PREFERRED, text="SEO")])
    assert result == ["Mandarin"]
