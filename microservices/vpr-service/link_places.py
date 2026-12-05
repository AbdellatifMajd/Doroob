"""Associe les photos Flickr aux lieux du catalogue quand leur titre nomme un lieu.

Utilisation (après import_places.py) :
    python link_places.py --dry-run        # statistiques et exemples, sans écrire
    python link_places.py                  # écrit les associations (status = auto)
    python link_places.py --replace        # recalcule : supprime d'abord les liens auto du titre

Les liens validés ou rejetés à la main ne sont jamais modifiés. Aucun appel réseau.
"""
import argparse
from collections import Counter

from config import load_settings
from place_catalog.linking import METHOD, TitleMatcher
from place_catalog.names import normalize
from place_catalog.store import load_catalog, save_links, titled_references

# Distance maximale entre le géotag d'une photo et le lieu que son titre nomme. Large, car les
# géotags Flickr peuvent être approximatifs et un monument se photographie de loin ; à ajuster
# avec la distribution des distances donnée par audit_references.py.
DEFAULT_MAX_DISTANCE_M = 2000


def main() -> None:
    args = parse_args()
    catalog = load_catalog()
    if not catalog:
        raise SystemExit("Catalogue vide : lance d'abord import_places.py")

    rules = load_settings().rules
    matcher = TitleMatcher(catalog, args.max_distance, rules.place_radius_m)
    names = {place.place_id: readable_name(place) for place in catalog}

    links, analysed = [], 0
    for reference in titled_references():
        analysed += 1
        links.extend(matcher.links(reference))

    report(links, analysed, names)
    if args.dry_run:
        print("\n--dry-run : rien n'est écrit")
        return

    written = save_links(links, replace_method=METHOD if args.replace else None)
    print(f"\nAssociations écrites ou mises à jour : {written}")


# Premier nom en alphabet latin (le nom principal OSM peut être en arabe)
def readable_name(place) -> str:
    return next((name for name in place.variants if normalize(name)), place.name)


def report(links, analysed: int, names: dict) -> None:
    by_confidence = Counter(link.confidence for link in links)
    linked = {link.reference_id for link in links if link.confidence == "MEDIUM"}
    print(f"Photos Flickr avec un titre : {analysed}")
    print(f"Associées à un seul lieu (MEDIUM) : {len(linked)}")
    print(f"Associations ambiguës (LOW, à valider) : {by_confidence['LOW']}")

    print("\nLieux les plus cités :")
    medium = Counter(names[link.place_id] for link in links if link.confidence == "MEDIUM")
    for name, count in medium.most_common(15):
        print(f"   {count:>6}  {name}")

    print("\nExemples :")
    for link in links[:10]:
        evidence = link.evidence
        print(f"   réf {link.reference_id} « {evidence['title']} » -> {names[link.place_id]}"
              f" ({link.confidence}, nom « {evidence['matched_name']} »,"
              f" {evidence['distance_m']} m)")


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--max-distance", type=float, default=DEFAULT_MAX_DISTANCE_M)
    parser.add_argument("--replace", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


if __name__ == "__main__":
    main()
