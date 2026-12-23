"""Remediation: interview scoring cannot be gamed by stuffing/negation."""

from app.services.intelligence import evaluate_answer_semantic

CONCEPTS = ["caching", "database", "scalability", "authentication"]
STRONG = (
    "First, I add Redis caching for hot product data because repeated database "
    "reads are slow, and set a short expiry so stale prices disappear. Then I "
    "index the Postgres database tables and paginate queries, for example by "
    "category, which keeps response times predictable as the catalogue grows. "
    "For scalability I run stateless API instances behind a load balancer and "
    "shard the database by tenant when a single node saturates. Authentication "
    "uses short-lived JWT access tokens with rotating refresh tokens stored "
    "hashed, so a leaked token expires quickly. The main trade-off is cache "
    "invalidation complexity versus latency."
)
STUFFED = "caching database scalability authentication first then because example trade-off " * 30
NEGATED = (
    "You should not use caching, never use a database, scalability is not "
    "needed and authentication should not use tokens or login sessions "
    "because it is simpler without them for example in small projects."
)
WEAK = "I would just make it faster somehow."


def test_strong_beats_stuffed_negated_weak():
    strong = evaluate_answer_semantic(CONCEPTS, STRONG)
    stuffed = evaluate_answer_semantic(CONCEPTS, STUFFED)
    negated = evaluate_answer_semantic(CONCEPTS, NEGATED)
    weak = evaluate_answer_semantic(CONCEPTS, WEAK)
    assert strong["overall"] >= 8
    assert stuffed["overall"] < strong["overall"] and stuffed["overall"] <= 4
    assert stuffed["repetition_detected"] is True
    assert stuffed["matched_concepts"] == []
    assert negated["overall"] <= 3
    assert set(negated["negated_concepts"]) == set(CONCEPTS)
    assert negated["matched_concepts"] == []
    assert weak["overall"] < 3
    assert "never creates assessment-verified" in strong["rubric_note"]


def test_repeated_concept_does_not_inflate_coverage():
    repeated = evaluate_answer_semantic(CONCEPTS, "caching " * 50 + "helps performance a lot here.")
    assert repeated["technical_correctness"] <= 25
