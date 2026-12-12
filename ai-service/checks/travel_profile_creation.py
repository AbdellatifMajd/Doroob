import json

from app.config import DEFAULT_QUESTIONNAIRE_PATH

ENDPOINT = "/travel-profile"


def payload(answers: dict) -> dict:
    return {"answers": answers}


def ids(profile: dict) -> list:
    return [restriction["id"] for restriction in profile["restrictions"]]


def error_locs(response) -> list[list]:
    return [error["loc"] for error in response.json()["detail"]]


# ----------------------------------------------------------------------
# Options prédéfinies
# ----------------------------------------------------------------------

def test_predefined_options_are_normalized_from_the_shared_questionnaire(client):
    response = client.post(ENDPOINT, json=payload({
        "1": {"selected": [1, 4]},
        "2": {"selected": [7]},
    }))

    assert response.status_code == 200
    profile = response.json()
    assert ids(profile) == [1, 4, 7]
    assert profile["restrictions"][0] == {
        "id": 1,
        "category": 1,
        "category_label": "PLACES AND SURROUNDINGS",
        "title": "Very touristy, crowded sites",
        "description": "Packed squares, queues and street hustlers, like Jemaa el-Fna square.",
        "tags": ["crowds", "mass-tourism", "noise", "waiting"],
        "source": "predefined",
        "matched_option_id": None,
        "origin_question_id": 1,
        "original_text": None,
    }
    assert profile["merged_duplicates"] == []


def test_every_predefined_option_matches_the_shared_questionnaire_exactly(client):
    questionnaire = json.loads(DEFAULT_QUESTIONNAIRE_PATH.read_text(encoding="utf-8"))
    answers, expected = {}, []
    for question in questionnaire["questions"]:
        answers[str(question["id"])] = {"selected": [option["id"] for option in question["options"]]}
        expected += [
            (option["id"], question["id"], question["category"], option["title"], option["description"],
             option["tags"])
            for option in question["options"]
        ]

    restrictions = client.post(ENDPOINT, json=payload(answers)).json()["restrictions"]

    assert len(restrictions) == 18
    assert [(r["id"], r["category"], r["category_label"], r["title"], r["description"], r["tags"])
            for r in restrictions] == expected


def test_empty_answers_return_an_empty_profile(client):
    response = client.post(ENDPOINT, json=payload({}))

    assert response.status_code == 200
    assert response.json()["restrictions"] == []
    assert response.json()["tags"] == []


def test_profile_contains_only_restrictions_and_tags_no_guessed_style(client):
    profile = client.post(ENDPOINT, json=payload({
        "4": {"selected": [16], "custom": ["Pas de réveil avant 9 h."]},
    })).json()

    assert set(profile) == {"generated_at", "raw_answers", "restrictions", "tags", "merged_duplicates"}


# ----------------------------------------------------------------------
# Tags
# ----------------------------------------------------------------------

def test_tags_of_selected_options_are_returned_once_each(client):
    # « crowds » est dans les options 1, 10 et 18 ; « long-journeys » dans 3 et 15.
    profile = client.post(ENDPOINT, json=payload({
        "1": {"selected": [1, 3]},
        "2": {"selected": [10]},
        "3": {"selected": [15]},
        "4": {"selected": [18]},
    })).json()

    assert profile["tags"] == [
        "crowds", "mass-tourism", "noise", "waiting",
        "desert", "heat", "outdoors", "long-journeys",
        "souks", "shopping", "haggling",
        "car",
        "groups",
    ]
    assert len(profile["tags"]) == len(set(profile["tags"]))


def test_custom_answers_have_no_tags(client):
    profile = client.post(ENDPOINT, json=payload({"3": {"custom": ["Villas de luxe"]}})).json()

    assert profile["restrictions"][0]["tags"] == []
    assert profile["tags"] == []


# ----------------------------------------------------------------------
# Réponses personnalisées : reprises telles qu'écrites, sans IA
# ----------------------------------------------------------------------

def test_custom_answers_are_kept_exactly_as_written(client):
    profile = client.post(ENDPOINT, json=payload({
        "3": {"selected": [11], "custom": ["Villas de luxe"]},
        "2": {"custom": ["Les activités de natation"]},
    })).json()

    # Ordre : options cochées d'abord, puis textes libres dans l'ordre du questionnaire.
    assert ids(profile) == [11, "custom_2_1", "custom_3_1"]
    assert profile["restrictions"][2] == {
        "id": "custom_3_1",
        "category": 3,
        "category_label": "ACCOMMODATION AND GETTING AROUND",
        "title": "Villas de luxe",
        "description": None,
        "tags": [],
        "source": "custom",
        "matched_option_id": None,
        "origin_question_id": 3,
        "original_text": "Villas de luxe",
    }
    assert profile["restrictions"][1]["title"] == "Les activités de natation"
    assert profile["restrictions"][1]["category"] == 2


def test_custom_answer_close_to_an_option_is_not_replaced_by_it(client):
    # « Riads modernes » ressemble à « Riads traditionnels » mais reste tel quel.
    profile = client.post(ENDPOINT, json=payload({"3": {"custom": ["Riads modernes"]}})).json()

    assert [r["title"] for r in profile["restrictions"]] == ["Riads modernes"]


def test_blank_custom_answers_are_ignored(client):
    profile = client.post(ENDPOINT, json=payload({
        "1": {"selected": [3], "custom": ["", "    ", None]},
    })).json()

    assert profile["raw_answers"]["1"] == {"selected": [3], "custom": []}
    assert ids(profile) == [3]


def test_custom_answer_identical_to_a_selected_option_is_not_added_twice(client):
    profile = client.post(ENDPOINT, json=payload({
        "2": {"selected": [10], "custom": ["SOUKS, shopping and haggling !"]},
    })).json()

    assert ids(profile) == [10]
    assert profile["merged_duplicates"] == [{
        "origin_question_id": 2,
        "original_text": "SOUKS, shopping and haggling !",
        "matched_restriction_id": 10,
    }]


def test_same_custom_answer_in_two_questions_is_added_once(client):
    profile = client.post(ENDPOINT, json=payload({
        "2": {"custom": ["Vendeurs qui insistent"]},
        "4": {"custom": ["vendeurs qui insistent"]},
    })).json()

    assert ids(profile) == ["custom_2_1"]
    assert profile["merged_duplicates"][0]["matched_restriction_id"] == "custom_2_1"


def test_custom_answers_never_remove_predefined_restrictions(client):
    profile = client.post(ENDPOINT, json=payload({
        "1": {"selected": [3, 1], "custom": ["Pas de bruit"]},
        "4": {"selected": [17]},
    })).json()

    assert ids(profile) == [3, 1, 17, "custom_1_1"]


# ----------------------------------------------------------------------
# Validation
# ----------------------------------------------------------------------

def test_unknown_question_is_rejected(client):
    response = client.post(ENDPOINT, json=payload({"99": {"selected": [3]}}))

    assert response.status_code == 422
    assert error_locs(response) == [["body", "answers", 99]]


def test_option_belonging_to_another_question_is_rejected(client):
    response = client.post(ENDPOINT, json=payload({"2": {"selected": [7, 3]}}))

    assert response.status_code == 422
    assert error_locs(response) == [["body", "answers", 2, "selected", 1]]


def test_option_selected_twice_is_rejected(client):
    response = client.post(ENDPOINT, json=payload({"2": {"selected": [7, 7]}}))

    assert response.status_code == 422
    assert error_locs(response) == [["body", "answers", 2, "selected", 1]]


def test_too_long_custom_answer_is_rejected(client):
    response = client.post(ENDPOINT, json=payload({"2": {"custom": ["x" * 501]}}))

    assert response.status_code == 422
    assert error_locs(response) == [["body", "answers", 2, "custom", 0]]


def test_malformed_body_is_rejected(client):
    assert client.post(ENDPOINT, json={}).status_code == 422
    assert client.post(ENDPOINT, json=payload({"2": {"selected": 7}})).status_code == 422
    assert client.post(ENDPOINT, json=payload({"2": {"unexpected": []}})).status_code == 422
    assert client.post(ENDPOINT, json=payload({"deux": {"selected": [7]}})).status_code == 422
    assert client.post(ENDPOINT, json={"questionnaire_version": "v1", "answers": {}}).status_code == 422
