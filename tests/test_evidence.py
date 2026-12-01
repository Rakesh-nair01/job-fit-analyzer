from job_fit.evidence import quote_in_resume, verify
from job_fit.models import Assessment, Requirement, Status

RESUME = "Led the launch of a mobile app used by 40,000 customers. Built dashboards in Tableau and SQL."


def test_exact_quote_found():
    assert quote_in_resume("Built dashboards in Tableau and SQL", RESUME)


def test_quote_is_case_and_punctuation_insensitive():
    assert quote_in_resume("led the launch of a mobile app used by 40,000 customers", RESUME)


def test_invented_quote_rejected():
    assert not quote_in_resume("Ran A/B tests on onboarding flows", RESUME)


def test_verify_downgrades_when_all_evidence_is_invented():
    a = Assessment(Requirement("R1", "A/B testing"), Status.MET, evidence=["Ran A/B tests weekly"])
    verify(a, RESUME)
    assert a.status == Status.GAP and a.evidence == [] and not a.verified


def test_verify_keeps_real_evidence():
    a = Assessment(Requirement("R1", "SQL"), Status.MET, evidence=["Built dashboards in Tableau and SQL"])
    verify(a, RESUME)
    assert a.status == Status.MET and a.verified


def test_pdf_ligatures_do_not_break_quotes():
    from job_fit.evidence import quote_in_resume
    resume = "I work deeply with engineers on technical trade-oﬀs and eﬃciency."
    assert quote_in_resume("work deeply with engineers on technical trade-offs", resume)
