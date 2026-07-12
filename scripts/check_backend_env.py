import argparse
import importlib
import json
import sys
from importlib import metadata
from typing import Callable


BACKENDS = ("chronos2", "chronos2_direct", "timesfm", "moirai2", "toto2")
EXPECTED_TOTO2_SOURCE_COMMIT = "c5dab989dfa06c97d515a290bb696911c7fddd2b"
EXPECTED_CHRONOS2_DIRECT_CHRONOS_VERSION = "2.2.2"
EXPECTED_CHRONOS2_DIRECT_TRANSFORMERS_VERSION = "4.57.6"
EXPECTED_CHRONOS2_DIRECT_TORCH_VERSION = "2.12.0"


def _parse_version(version: str) -> tuple[int, ...]:
    parts = []
    for raw in version.replace("+", ".").split("."):
        if raw.isdigit():
            parts.append(int(raw))
        else:
            digits = "".join(ch for ch in raw if ch.isdigit())
            if digits:
                parts.append(int(digits))
            break

    return tuple(parts)


def _version_lt(version: str, upper_bound: str) -> bool:
    return _parse_version(version) < _parse_version(upper_bound)


def _version_gte(version: str, lower_bound: str) -> bool:
    return _parse_version(version) >= _parse_version(lower_bound)


def _base_version(version: str) -> str:
    return version.split("+", maxsplit=1)[0]


def _get_package_version(package_name: str) -> str:
    try:
        return metadata.version(package_name)
    except metadata.PackageNotFoundError:
        return "unknown"


def _get_direct_url_info(package_name: str) -> dict:
    try:
        dist = metadata.distribution(package_name)
    except metadata.PackageNotFoundError:
        return {}

    direct = dist.read_text("direct_url.json")
    if not direct:
        return {}

    try:
        return json.loads(direct)
    except json.JSONDecodeError:
        return {}


def _check_import(module_name: str, report: list[str]) -> object:
    try:
        module = importlib.import_module(module_name)
    except ImportError as exc:
        raise RuntimeError(f"Could not import {module_name!r}: {exc}") from exc

    report.append(f"import {module_name}: ok")
    return module


def check_chronos2() -> list[str]:
    """Check imports and recorded version bounds for the AutoGluon Chronos-2 backend."""

    report: list[str] = []

    ag_module = _check_import("autogluon.timeseries", report)
    if not hasattr(ag_module, "TimeSeriesPredictor"):
        raise RuntimeError("autogluon.timeseries does not expose TimeSeriesPredictor.")

    report.append("TimeSeriesPredictor: ok")

    transformers = _check_import("transformers", report)
    transformers_version = getattr(transformers, "__version__", "unknown")
    report.append(f"transformers version: {transformers_version}")

    if transformers_version != "unknown" and not _version_lt(transformers_version, "4.58"):
        raise RuntimeError(
            "Chronos-2 via AutoGluon recorded compatibility profile expects transformers<4.58. "
            f"Found transformers=={transformers_version}."
        )

    report.append(f"autogluon.timeseries version: {_get_package_version('autogluon.timeseries')}")
    report.append("backend chronos2: ok")
    return report


def check_chronos2_direct() -> list[str]:
    """Check imports and the recorded pinned versions for the direct Chronos2 backend."""

    report: list[str] = []

    python_version = sys.version.split()[0]
    report.append(f"python version: {python_version}")

    if sys.version_info < (3, 11):
        raise RuntimeError(
            f"Chronos2 direct backend should use Python >=3.11, got {python_version}."
        )

    chronos_module = _check_import("chronos", report)
    torch = _check_import("torch", report)
    _check_import("transformers", report)

    if not hasattr(chronos_module, "Chronos2Pipeline"):
        raise RuntimeError("chronos does not expose Chronos2Pipeline.")

    report.append("Chronos2Pipeline: ok")

    chronos_version = _get_package_version("chronos-forecasting")
    transformers_version = _get_package_version("transformers")
    torch_version = getattr(torch, "__version__", _get_package_version("torch"))

    if chronos_version != EXPECTED_CHRONOS2_DIRECT_CHRONOS_VERSION:
        raise RuntimeError(
            "Chronos2 direct backend recorded compatibility profile expects "
            f"chronos-forecasting=={EXPECTED_CHRONOS2_DIRECT_CHRONOS_VERSION}. "
            f"Found chronos-forecasting=={chronos_version}."
        )

    if transformers_version != EXPECTED_CHRONOS2_DIRECT_TRANSFORMERS_VERSION:
        raise RuntimeError(
            "Chronos2 direct backend recorded compatibility profile expects "
            f"transformers=={EXPECTED_CHRONOS2_DIRECT_TRANSFORMERS_VERSION}. "
            f"Found transformers=={transformers_version}."
        )

    if _base_version(torch_version) != EXPECTED_CHRONOS2_DIRECT_TORCH_VERSION:
        raise RuntimeError(
            "Chronos2 direct backend recorded compatibility profile expects "
            f"torch=={EXPECTED_CHRONOS2_DIRECT_TORCH_VERSION}. "
            f"Found torch=={torch_version}."
        )

    report.append(f"chronos-forecasting version: {chronos_version}")
    report.append(f"torch version: {torch_version}")
    report.append(f"transformers version: {transformers_version}")

    cuda_available = bool(torch.cuda.is_available())
    report.append(f"cuda_available: {cuda_available}")
    if cuda_available:
        report.append(f"cuda_device: {torch.cuda.get_device_name(0)}")

    report.append("backend chronos2_direct: ok")
    return report


def check_timesfm() -> list[str]:
    """Check that Transformers exposes the TimesFM 2.5 prediction class."""

    report: list[str] = []

    transformers = _check_import("transformers", report)
    transformers_version = getattr(transformers, "__version__", "unknown")
    report.append(f"transformers version: {transformers_version}")

    if transformers_version != "unknown" and not _version_gte(transformers_version, "5.6.2"):
        raise RuntimeError(
            "TimesFM 2.5 requires transformers>=5.6.2 for "
            "TimesFm2_5ModelForPrediction. "
            f"Found transformers=={transformers_version}."
        )

    if not hasattr(transformers, "TimesFm2_5ModelForPrediction"):
        raise RuntimeError(
            "transformers does not expose TimesFm2_5ModelForPrediction. "
            "Do not fallback to TimesFmModelForPrediction."
        )

    report.append("TimesFm2_5ModelForPrediction: ok")
    report.append("backend timesfm: ok")
    return report


def check_moirai2() -> list[str]:
    """Check imports and the recorded Uni2TS version for the Moirai2 backend."""

    report: list[str] = []

    _check_import("uni2ts", report)
    _check_import("gluonts", report)
    moirai2_module = _check_import("uni2ts.model.moirai2", report)

    if not hasattr(moirai2_module, "Moirai2Forecast"):
        raise RuntimeError("uni2ts.model.moirai2 does not expose Moirai2Forecast.")

    if not hasattr(moirai2_module, "Moirai2Module"):
        raise RuntimeError("uni2ts.model.moirai2 does not expose Moirai2Module.")

    report.append("Moirai2Forecast: ok")
    report.append("Moirai2Module: ok")

    uni2ts_version = _get_package_version("uni2ts")
    report.append(f"uni2ts version: {uni2ts_version}")

    if uni2ts_version != "unknown" and uni2ts_version != "2.0.0":
        raise RuntimeError(
            "Moirai2 backend recorded compatibility profile expects uni2ts==2.0.0. "
            f"Found uni2ts=={uni2ts_version}."
        )

    report.append(f"gluonts version: {_get_package_version('gluonts')}")
    report.append("backend moirai2: ok")
    return report


def check_toto2() -> list[str]:
    """Check imports, Python version, and source commit for the Toto2 backend."""

    report: list[str] = []

    python_version = sys.version.split()[0]
    report.append(f"python version: {python_version}")

    if sys.version_info < (3, 12):
        raise RuntimeError(f"Toto2 backend should use Python >=3.12, got {python_version}.")

    toto2_module = _check_import("toto2", report)
    torch = _check_import("torch", report)

    if not hasattr(toto2_module, "Toto2Model"):
        raise RuntimeError("toto2 does not expose Toto2Model.")

    report.append("Toto2Model: ok")
    report.append(f"toto-2 version: {_get_package_version('toto-2')}")
    torch_version = getattr(torch, "__version__", _get_package_version("torch"))
    report.append(f"torch version: {torch_version}")
    cuda_available = bool(torch.cuda.is_available())
    report.append(f"cuda_available: {cuda_available}")
    if cuda_available:
        report.append(f"cuda_device: {torch.cuda.get_device_name(0)}")

    direct_url = _get_direct_url_info("toto-2")
    vcs_info = direct_url.get("vcs_info", {})
    commit_id = vcs_info.get("commit_id")
    if commit_id != EXPECTED_TOTO2_SOURCE_COMMIT:
        raise RuntimeError(
            "Toto2 backend recorded compatibility profile expects DataDog/toto commit "
            f"{EXPECTED_TOTO2_SOURCE_COMMIT}. Found commit_id={commit_id!r}."
        )

    report.append(f"toto-2 source commit: {commit_id}")

    report.append("backend toto2: ok")
    return report


CHECKERS: dict[str, Callable[[], list[str]]] = {
    "chronos2": check_chronos2,
    "chronos2_direct": check_chronos2_direct,
    "timesfm": check_timesfm,
    "moirai2": check_moirai2,
    "toto2": check_toto2,
}


def check_backend(backend: str) -> list[str]:
    """Run one backend environment checker and return its diagnostic lines."""

    if backend not in CHECKERS:
        available = ", ".join(BACKENDS)
        raise ValueError(f"Unknown backend={backend!r}. Available backends: {available}.")

    return CHECKERS[backend]()


def main() -> None:
    """CLI entry point for backend environment diagnostics."""

    parser = argparse.ArgumentParser(description="Check backend-specific environment health.")
    parser.add_argument("--backend", required=True, choices=BACKENDS)
    args = parser.parse_args()

    report = check_backend(args.backend)

    for line in report:
        print(line)

    print("Run `python -m pip check` separately to validate package requirements.")


if __name__ == "__main__":
    main()
