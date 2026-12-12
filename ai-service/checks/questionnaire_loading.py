from app.config import DEFAULT_QUESTIONNAIRE_PATH
from app.questionnaire import QuestionnaireRepository
from app.restrictions import normalize_title


def test_shared_questionnaire_has_4_questions_and_18_options():
    repository = QuestionnaireRepository(DEFAULT_QUESTIONNAIRE_PATH)

    assert repository.question_ids() == [1, 2, 3, 4]
    assert repository.option_ids() == list(range(1, 19))


def test_every_option_has_tags():
    repository = QuestionnaireRepository(DEFAULT_QUESTIONNAIRE_PATH)

    for question in repository.questions():
        for option in question["options"]:
            assert option["tags"], option["title"]
            assert all(isinstance(tag, str) and tag for tag in option["tags"])


def test_option_is_found_only_within_its_own_question():
    repository = QuestionnaireRepository(DEFAULT_QUESTIONNAIRE_PATH)

    assert repository.option(1, 3) == {
        "id": 3,
        "title": "Desert and intense heat",
        "description": "Dunes, long dirt tracks, sand and extreme temperatures.",
        "tags": ["desert", "heat", "outdoors", "long-journeys"],
        "image": "https://images.unsplash.com/photo-1473580044384-7ba9967e16a0?w=400&h=400&fit=crop&auto=format",
    }
    assert repository.option(2, 3) is None
    assert repository.find_option(18)[0] == 4
    assert repository.find_option(99) is None


def test_title_normalization_ignores_case_accents_punctuation_and_leading_article():
    assert normalize_title("Les ambiances festives et bruyantes") == \
        normalize_title("  AMBIANCES festives, et bruyantes !")
    assert normalize_title("Les événements très animés") == "evenements tres animes"
    assert normalize_title(" ... ") == ""
