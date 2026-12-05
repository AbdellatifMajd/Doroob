"""Noms de lieux : normalisation et reconnaissance dans un titre de photo, en plusieurs langues.

« Mezquita Koutubia » et « Koutoubia Mosque » désignent le même lieu : on compare les mots
distinctifs (« koutubia » ~ « koutoubia »), pas les mots génériques (mosquée, mezquita...).
"""
import re
import unicodedata

from rapidfuzz import fuzz, process

# Mots génériques : ils décrivent un type de lieu, pas un lieu précis
GENERIC_WORDS = {
    # articles et liaisons
    "the", "of", "and", "at", "in", "a", "an", "le", "la", "les", "l", "de", "du", "des", "d",
    "et", "el", "al", "y", "del", "los", "las", "il", "lo", "di", "della", "e", "der", "die",
    "das", "und", "von", "ou", "sur", "en", "to", "from", "with", "on", "view", "vue",
    # ville et pays
    "marrakech", "marrakesh", "marrakesch", "marraquech", "marrakeche", "marrakeck", "maroc",
    "morocco", "marokko", "marruecos", "marocco", "medina", "ville", "city",
    # types de lieux
    "mosque", "mosquee", "mezquita", "moschea", "moschee", "masjid", "jamaa", "minaret",
    "minarete", "palace", "palais", "palacio", "palazzo", "palast", "garden", "gardens",
    "jardin", "jardins", "jardines", "giardino", "giardini", "garten", "museum", "musee",
    "museo", "square", "place", "plaza", "piazza", "platz", "gate", "porte", "puerta", "porta",
    "tor", "bab", "tomb", "tombs", "tombeaux", "tombeau", "tumbas", "tombe", "souk", "souks",
    "market", "marche", "mercado", "mercato", "restaurant", "ristorante", "restaurante", "cafe",
    "caffe", "coffee", "hotel", "riad", "dar", "hammam", "fountain", "fontaine", "fuente",
    "fontana", "park", "parc", "parque", "parco", "street", "rue", "calle", "via", "derb",
}

# Mots génériques qui indiquent la catégorie : départagent deux lieux de même nom
CATEGORY_WORDS = {
    "mosque": {"mosque", "mosquee", "mezquita", "moschea", "moschee", "masjid", "jamaa",
               "minaret", "minarete"},
    "garden": {"garden", "gardens", "jardin", "jardins", "jardines", "giardino", "garten"},
    "park": {"park", "parc", "parque", "parco"},
    "palace": {"palace", "palais", "palacio", "palazzo", "palast"},
    "museum": {"museum", "musee", "museo"},
    "square": {"square", "place", "plaza", "piazza", "platz"},
    "gate": {"gate", "porte", "puerta", "porta", "tor", "bab"},
    "tomb": {"tomb", "tombs", "tombeaux", "tombeau", "tumbas", "tombe"},
    "market": {"souk", "souks", "market", "marche", "mercado", "mercato"},
    "restaurant": {"restaurant", "ristorante", "restaurante"},
    "cafe": {"cafe", "caffe", "coffee"},
    "hotel": {"hotel"},
    "riad": {"riad", "dar"},
}

TOKEN_SIMILARITY = 85   # rapidfuzz.fuzz.ratio, sur 100
MIN_FUZZY_LENGTH = 5    # en dessous, le mot doit être identique (« bab », « dar »...)


def normalize(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", ascii_text.lower()).strip()


def words(text: str) -> list[str]:
    return normalize(text).split()


def distinctive_words(text: str) -> tuple[str, ...]:
    return tuple(word for word in words(text)
                 if word not in GENERIC_WORDS and len(word) >= 3 and not word.isdigit())


def category_hints(text: str) -> set[str]:
    present = set(words(text))
    return {category for category, hints in CATEGORY_WORDS.items() if present & hints}


def similar(a: str, b: str) -> float:
    if a == b:
        return 100.0
    if min(len(a), len(b)) < MIN_FUZZY_LENGTH:
        return 0.0
    return fuzz.ratio(a, b)


# Mots du vocabulaire (noms de lieux) proches d'un mot de titre : {mot: similarité}
def close_words(word: str, vocabulary: list[str]) -> dict[str, float]:
    if len(word) < MIN_FUZZY_LENGTH:
        return {word: 100.0} if word in vocabulary else {}
    found = process.extract(word, vocabulary, scorer=fuzz.ratio, score_cutoff=TOKEN_SIMILARITY,
                            limit=None)
    return {match: score for match, score, _ in found if similar(word, match) >= TOKEN_SIMILARITY}


# Tous les mots distinctifs du nom doivent apparaître dans le titre : score moyen, sinon None
def name_score(name_words: tuple[str, ...], title_matches: dict[str, float]) -> float | None:
    if not name_words or any(word not in title_matches for word in name_words):
        return None
    return sum(title_matches[word] for word in name_words) / len(name_words)
