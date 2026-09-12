from collections import Counter

from choque.recruitment_question_bank import DEFAULT_QUESTIONS, GROUPS


def test_hard_question_bank_has_safe_distribution_and_traceable_sources() -> None:
    quotas = {code: count for code, _name, _position, count in GROUPS}
    pool = Counter(str(question["group"]) for question in DEFAULT_QUESTIONS)

    assert len(DEFAULT_QUESTIONS) == 40
    assert sum(quotas.values()) == 30
    assert set(pool) == set(quotas)
    assert all(pool[group] >= quota for group, quota in quotas.items())
    assert len({question["stable_key"] for question in DEFAULT_QUESTIONS}) == 40
    assert all(question["difficulty"] == "HARD" for question in DEFAULT_QUESTIONS)
    assert all(question["security_level"] == "STRICT" for question in DEFAULT_QUESTIONS)
    assert all(question["description"].startswith("Base normativa:") for question in DEFAULT_QUESTIONS)
    assert all(
        "https://wiki.brasilgamingrealista.com/" in question["description"]
        for question in DEFAULT_QUESTIONS
    )


def test_multiple_choice_questions_have_one_hidden_answer_and_unique_options() -> None:
    choices = [
        question for question in DEFAULT_QUESTIONS if question["question_type"] == "SINGLE_SELECT"
    ]

    assert len(choices) >= 25
    for question in choices:
        options = list(question["options"])
        assert len(options) == 4
        assert len(set(options)) == 4
        assert question["expected_answer"] in options


def test_character_questions_require_substantive_human_review() -> None:
    written = [question for question in DEFAULT_QUESTIONS if question["question_type"] == "LONG_TEXT"]

    assert len(written) >= 8
    assert all(int(question["min_length"]) >= 120 for question in written)
    assert all(question["evaluation_criteria"] for question in written)
    assert sum(bool(question["eliminatory"]) for question in DEFAULT_QUESTIONS) >= 7
