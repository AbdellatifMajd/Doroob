"""Manifeste de l'index FAISS (megaloc.index.json) : de quoi l'index est fait.

Il empêche d'interroger un index avec un autre modèle ou un autre prétraitement que ceux qui
l'ont construit : les scores seraient faux sans aucune erreur visible.
"""
import json
from datetime import UTC, datetime
from pathlib import Path


def manifest_path(index_path: Path) -> Path:
    return index_path.with_name(index_path.name + ".json")


def read_manifest(index_path: Path) -> dict | None:
    path = manifest_path(index_path)
    if not path.exists():
        return None
    return json.loads(path.read_text())


def write_manifest(index_path: Path, details: dict) -> Path:
    path = manifest_path(index_path)
    temp = path.with_suffix(".tmp")
    content = {"created_at": datetime.now(UTC).isoformat(timespec="seconds"), **details}
    temp.write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n")
    temp.replace(path)
    return path


# Problèmes bloquants, puis avertissements, pour le modèle chargé et cet index
def compatibility(manifest: dict | None, version: str, fingerprint: str) -> tuple[list, list]:
    if manifest is None:
        return [], ["index sans manifeste (construit avant le suivi des versions) :"
                    " compatibilité à vérifier avec check_pipeline.py"]

    errors, warnings = [], []
    if manifest.get("embedding_version") != version:
        errors.append(f"prétraitement de l'index {manifest.get('embedding_version')!r},"
                      f" celui du service {version!r} : recalculer les embeddings")
    expected = manifest.get("model_fingerprint")
    if expected and expected != fingerprint:
        errors.append(f"index calculé avec le modèle {expected}, modèle chargé {fingerprint} :"
                      " vérifier VPR_MEGALOC_REPO ou recalculer les embeddings")
    if not expected:
        warnings.append("empreinte du modèle inconnue (embeddings anciens) : vérifier avec"
                        " check_pipeline.py")
    if manifest.get("legacy_files"):
        warnings.append(f"{manifest['legacy_files']} fichier(s) d'embeddings sans version :"
                        " compatibilité vérifiée par échantillon (check_pipeline.py)")
    return errors, warnings
