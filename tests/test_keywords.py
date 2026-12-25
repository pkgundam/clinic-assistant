from rag.keywords import normalize


def test_codes_lose_their_dash():
    assert normalize("What is NP-20 on my bill?") == "what is np20 on my bill?"


def test_a_code_without_a_dash_is_the_same_word():
    assert normalize("NP20") == "np20"


def test_other_dashes_stay():
    assert normalize("follow-up") == "follow-up"
    assert normalize("010-4400") == "010-4400"
