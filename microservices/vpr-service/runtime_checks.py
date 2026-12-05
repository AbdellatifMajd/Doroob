"""Contrôles de l'environnement d'exécution : bibliothèques OpenMP chargées dans le processus.

Sur macOS, les wheels pip de PyTorch et de faiss-cpu embarquent chacune leur propre libomp.
Chargées ensemble, deux copies d'OpenMP coexistent : arrêt « OMP: Error #15 » ou plantage.
Ce contrôle refuse de démarrer avant toute recherche, avec la marche à suivre (README).
"""
import ctypes
import os
import sys

# Runtimes OpenMP qui refusent de coexister (LLVM et Intel) ; libgomp tolère plusieurs copies
CONFLICTING = ("libomp", "libiomp5")


def loaded_openmp_runtimes() -> list[str]:
    """Chemins réels des bibliothèques OpenMP chargées (un lien symbolique compte une fois)."""
    return sorted({
        os.path.realpath(path) for path in _loaded_libraries()
        if os.path.basename(path).startswith((*CONFLICTING, "libgomp"))
    })


def openmp_conflict() -> str | None:
    duplicates = [path for path in loaded_openmp_runtimes()
                  if os.path.basename(path).startswith(CONFLICTING)]
    if len(duplicates) < 2:
        return None
    return (
        "deux copies d'OpenMP sont chargées (" + " et ".join(duplicates) + "), une par PyTorch et"
        " une par faiss-cpu. Installe l'environnement conda-forge (README, « Installation macOS »)"
        " pour qu'ils partagent la même libomp."
    )


def tolerated_by_user() -> bool:
    return os.getenv("KMP_DUPLICATE_LIB_OK", "").upper() == "TRUE"


def _loaded_libraries() -> list[str]:
    if sys.platform == "darwin":
        return _dyld_images()
    if sys.platform.startswith("linux"):
        return _proc_maps()
    return []


def _dyld_images() -> list[str]:
    system = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    system._dyld_image_count.restype = ctypes.c_uint32
    system._dyld_get_image_name.restype = ctypes.c_char_p
    system._dyld_get_image_name.argtypes = [ctypes.c_uint32]
    names = (system._dyld_get_image_name(i) for i in range(system._dyld_image_count()))
    return [name.decode() for name in names if name]


def _proc_maps() -> list[str]:
    with open("/proc/self/maps") as maps:
        paths = {line.split()[-1] for line in maps if "/" in line}
    return [path for path in paths if ".so" in os.path.basename(path)]
