"""Fix Phase 1 item 7: interview scorer synonym word boundaries."""

from app.services.intelligence import evaluate_answer_semantic


def test_synonym_substring_inside_other_words_earns_no_credit():
    # "state" inside "statement", "api" inside "rapid"/"capital",
    # "table" inside "comfortable", "cache" inside "cached" is a real
    # mention only when it stands as its own word.
    answer = (
        "The statement was rapid and comfortable for everyone involved in "
        "the capital project because the team planned the work carefully "
        "with examples and clear reasoning throughout the whole process."
    )
    result = evaluate_answer_semantic(["state", "api", "database"], answer)
    assert result["matched_concepts"] == [], result


def test_standalone_synonyms_still_earn_credit():
    answer = (
        "I keep state in a context provider because components need shared "
        "values, and the api endpoint returns JSON over http for each "
        "request, for example when the dashboard loads student data."
    )
    result = evaluate_answer_semantic(["state", "api"], answer)
    assert set(result["matched_concepts"]) == {"state", "api"}, result


def test_plural_synonyms_earn_credit():
    answer = (
        "Database indexes speed up lookups because the engine can seek "
        "directly to matching rows instead of scanning every record, "
        "for example when filtering students by their institution."
    )
    result = evaluate_answer_semantic(["database"], answer)
    assert result["matched_concepts"] == ["database"], result
