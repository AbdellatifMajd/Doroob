"""Catalogue des lieux : lecture d'une réponse Overpass et association par le titre (sans réseau).

Les éléments OSM ci-dessous sont des données de test (identifiants et coordonnées approximatifs).
"""
from mapillary import _provenance
from place_catalog import osm
from place_catalog.linking import CatalogPlace, TitledReference, TitleMatcher
from place_catalog.names import distinctive_words, normalize

OVERPASS_SAMPLE = {
    "elements": [
        {"type": "way", "id": 1, "center": {"lat": 31.62367, "lon": -7.99372},
         "tags": {"name": "جامع الكتبية", "name:fr": "Mosquée Koutoubia",
                  "name:en": "Koutoubia Mosque", "name:es": "Mezquita Kutubía",
                  "amenity": "place_of_worship", "religion": "muslim", "wikidata": "Q1"}},
        {"type": "node", "id": 2, "lat": 31.62580, "lon": -7.98910,
         "tags": {"name": "Jemaa el-Fna", "alt_name": "Djemaa el Fna;Jamaa el Fna",
                  "place": "square"}},
        {"type": "way", "id": 3, "center": {"lat": 31.64170, "lon": -8.00330},
         "tags": {"name": "Jardin Majorelle", "leisure": "garden"}},
        {"type": "node", "id": 4, "lat": 31.63000, "lon": -7.99000,
         "tags": {"name": "Café Majorelle", "amenity": "cafe"}},
        {"type": "node", "id": 5, "lat": 31.62000, "lon": -7.98000,
         "tags": {"name": "Riad Dar Zitoun", "tourism": "guest_house"}},
        {"type": "node", "id": 6, "lat": 31.62, "lon": -7.98, "tags": {"shop": "bakery"}},
    ]
}


def catalog():
    places = osm.parse(OVERPASS_SAMPLE)
    return [
        CatalogPlace(index, place.name, place.category, place.latitude, place.longitude,
                     (place.name, *place.names.values(), *place.alt_names))
        for index, place in enumerate(places, start=1)
    ]


def matcher():
    return TitleMatcher(catalog(), max_distance_m=2000, same_place_m=100)


def test_overpass_elements_become_places_with_names_and_categories():
    places = {place.external_id: place for place in osm.parse(OVERPASS_SAMPLE)}

    koutoubia = places["way/1"]
    assert koutoubia.category == "mosque"
    assert koutoubia.names["fr"] == "Mosquée Koutoubia"
    assert koutoubia.wikidata_id == "Q1"
    assert (koutoubia.latitude, koutoubia.longitude) == (31.62367, -7.99372)
    assert places["node/2"].alt_names == ("Djemaa el Fna", "Jamaa el Fna")
    assert places["node/5"].category == "riad"
    assert "node/6" not in places  # sans nom : ignoré


def test_names_are_compared_without_accents_and_generic_words():
    assert normalize("Mezquita Kutubía !") == "mezquita kutubia"
    assert distinctive_words("Mezquita Koutubia, Marrakech") == ("koutubia",)
    assert distinctive_words("La place Jemaa el-Fna") == ("jemaa", "fna")


def test_spanish_title_names_the_koutoubia_with_medium_confidence():
    reference = TitledReference(31878, "Mezquita Koutubia", 31.621465, -7.999988)

    links = matcher().links(reference)

    assert [(link.place_id, link.confidence) for link in links] == [(1, "MEDIUM")]
    assert links[0].evidence["distance_m"] == 642
    assert links[0].evidence["title"] == "Mezquita Koutubia"


def test_alternative_spellings_are_recognised():
    links = matcher().links(TitledReference(1, "Djemaa el Fna at night", 31.6259, -7.9890))

    assert [link.place_id for link in links] == [2]


def test_a_title_without_place_name_is_not_linked():
    assert matcher().links(TitledReference(1, "Marrakech day 2", 31.62, -7.99)) == []


def test_place_too_far_from_the_geotag_is_not_linked():
    far_away = TitledReference(1, "Koutoubia", 31.70, -7.90)  # environ 12 km

    assert matcher().links(far_away) == []


def test_two_places_with_the_same_name_stay_uncertain():
    links = matcher().links(TitledReference(1, "Majorelle", 31.635, -7.995))

    assert sorted(link.place_id for link in links) == [3, 4]
    assert {link.confidence for link in links} == {"LOW"}


def test_category_word_in_the_title_picks_the_right_place():
    links = matcher().links(TitledReference(1, "Jardin Majorelle", 31.635, -7.995))

    assert [(link.place_id, link.confidence) for link in links] == [(3, "MEDIUM")]


def test_mapillary_provenance_keeps_only_known_values():
    image = {"id": "123", "sequence": "seq-1", "creator": {"id": "42", "username": "x"},
             "computed_geometry": {"type": "Point"}}

    assert _provenance(image) == ("123", {"sequence": "seq-1", "creator_id": "42",
                                          "position_source": "computed"})
