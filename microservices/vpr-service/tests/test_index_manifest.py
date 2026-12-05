from index_manifest import compatibility, read_manifest, write_manifest

VERSION = "megaloc-322-imagenet-l2-v1"


def test_manifest_round_trip(tmp_path):
    index_path = tmp_path / "megaloc.index"

    write_manifest(index_path, {"embedding_version": VERSION, "count": 3})

    manifest = read_manifest(index_path)
    assert manifest["count"] == 3
    assert "created_at" in manifest


def test_index_without_manifest_is_only_a_warning():
    errors, warnings = compatibility(None, VERSION, "abc")

    assert errors == []
    assert "sans manifeste" in warnings[0]


def test_other_model_or_preprocessing_is_refused():
    manifest = {"embedding_version": "autre", "model_fingerprint": "111"}

    errors, _ = compatibility(manifest, VERSION, "222")

    assert len(errors) == 2


def test_same_model_and_version_are_accepted():
    manifest = {"embedding_version": VERSION, "model_fingerprint": "222", "legacy_files": 0}

    assert compatibility(manifest, VERSION, "222") == ([], [])
