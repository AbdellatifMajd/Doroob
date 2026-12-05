import runtime_checks


def test_one_openmp_reached_by_two_paths_is_not_a_conflict(monkeypatch, tmp_path):
    real = tmp_path / "torch" / "libomp.dylib"
    real.parent.mkdir()
    real.write_bytes(b"")
    link = tmp_path / "faiss-libomp.dylib"
    link.symlink_to(real)
    monkeypatch.setattr(runtime_checks, "_loaded_libraries", lambda: [str(real), str(link)])

    assert runtime_checks.openmp_conflict() is None


def test_two_copies_of_libomp_are_a_conflict(monkeypatch):
    monkeypatch.setattr(runtime_checks, "_loaded_libraries", lambda: [
        "/venv/torch/lib/libomp.dylib", "/venv/faiss/.dylibs/libomp.dylib", "/usr/lib/libz.dylib",
    ])

    conflict = runtime_checks.openmp_conflict()

    assert "/venv/torch/lib/libomp.dylib" in conflict
    assert "conda-forge" in conflict


def test_several_gnu_openmp_copies_are_tolerated(monkeypatch):
    monkeypatch.setattr(runtime_checks, "_loaded_libraries", lambda: [
        "/a/libgomp-a34b3233.so.1", "/b/libgomp.so.1",
    ])

    assert runtime_checks.openmp_conflict() is None


def test_current_process_can_be_inspected():
    assert isinstance(runtime_checks.loaded_openmp_runtimes(), list)
