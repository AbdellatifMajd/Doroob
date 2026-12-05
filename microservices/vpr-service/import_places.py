"""Importe les lieux touristiques d'OpenStreetMap dans la table places (une seule requête Overpass).

Utilisation (environnement actif, depuis microservices/vpr-service, migrations appliquées) :
    python import_places.py                         # télécharge, garde une copie, importe
    python import_places.py --from-file data/places/osm-20261205.json   # réimport hors ligne
    python import_places.py --dry-run               # affiche sans écrire

La réponse brute est conservée dans data/places/ (provenance, réimport reproductible).
Réimporter met à jour les lieux existants (même identifiant OSM) sans créer de doublons.
"""
import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from config import load_settings
from place_catalog import osm


def main() -> None:
    args = parse_args()
    payload = load_payload(args)
    places = osm.parse(payload)

    print(f"Éléments OSM reçus : {len(payload.get('elements', []))}")
    print(f"Lieux retenus (nommés, catégorie connue) : {len(places)}")
    for category, count in Counter(place.category for place in places).most_common():
        print(f"   {category:<16}{count}")

    if args.dry_run:
        print("\n--dry-run : rien n'est écrit")
        return

    from place_catalog.store import upsert_places

    print(f"\nLieux importés ou mis à jour : {upsert_places(places)}")


def load_payload(args) -> dict:
    if args.from_file:
        return json.loads(Path(args.from_file).read_text())

    bbox = tuple(float(value) for value in args.bbox.split(","))
    print(f"Requête Overpass ({osm.OVERPASS_URL}) sur la zone {bbox}…")
    payload = osm.fetch(bbox)
    print(f"Copie de la réponse : {save_copy(payload)}")
    return payload


def save_copy(payload: dict) -> Path:
    folder = load_settings().data_dir / "places"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"osm-{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False))
    return path


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--bbox", default=",".join(map(str, osm.MARRAKECH_BBOX)),
                        help="ouest,sud,est,nord (défaut : la zone de collect.py)")
    parser.add_argument("--from-file", help="réponse Overpass déjà téléchargée")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


if __name__ == "__main__":
    main()
