import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest


def load_check_backend_env_module():
    script_path = Path(__file__).resolve().parents[1] / "scripts" / "check_backend_env.py"
    spec = importlib.util.spec_from_file_location("check_backend_env", script_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_check_timesfm_accepts_required_class(monkeypatch):
    module = load_check_backend_env_module()
    fake_transformers = SimpleNamespace(
        __version__="5.6.2",
        TimesFm2_5ModelForPrediction=object,
    )

    monkeypatch.setattr(
        module.importlib,
        "import_module",
        lambda name: fake_transformers if name == "transformers" else None,
    )

    report = module.check_timesfm()

    assert "TimesFm2_5ModelForPrediction: ok" in report
    assert "backend timesfm: ok" in report


def test_check_timesfm_rejects_old_transformers(monkeypatch):
    module = load_check_backend_env_module()
    fake_transformers = SimpleNamespace(__version__="4.57.6")

    monkeypatch.setattr(
        module.importlib,
        "import_module",
        lambda name: fake_transformers if name == "transformers" else None,
    )

    with pytest.raises(RuntimeError, match="transformers>=5.6.2"):
        module.check_timesfm()


def test_check_chronos2_rejects_new_transformers(monkeypatch):
    module = load_check_backend_env_module()
    fake_autogluon = SimpleNamespace(TimeSeriesPredictor=object)
    fake_transformers = SimpleNamespace(__version__="5.6.2")

    def fake_import(name):
        if name == "autogluon.timeseries":
            return fake_autogluon
        if name == "transformers":
            return fake_transformers
        raise ImportError(name)

    monkeypatch.setattr(module.importlib, "import_module", fake_import)

    with pytest.raises(RuntimeError, match="transformers<4.58"):
        module.check_chronos2()


def test_check_moirai2_accepts_expected_modules(monkeypatch):
    module = load_check_backend_env_module()
    fake_moirai2 = SimpleNamespace(Moirai2Forecast=object, Moirai2Module=object)

    def fake_import(name):
        if name in {"uni2ts", "gluonts"}:
            return SimpleNamespace()
        if name == "uni2ts.model.moirai2":
            return fake_moirai2
        raise ImportError(name)

    def fake_version(package_name):
        versions = {
            "uni2ts": "2.0.0",
            "gluonts": "0.14.4",
        }
        return versions[package_name]

    monkeypatch.setattr(module.importlib, "import_module", fake_import)
    monkeypatch.setattr(module.metadata, "version", fake_version)

    report = module.check_moirai2()

    assert "Moirai2Forecast: ok" in report
    assert "backend moirai2: ok" in report


def test_check_toto2_accepts_expected_module(monkeypatch):
    module = load_check_backend_env_module()
    fake_toto2 = SimpleNamespace(Toto2Model=object)

    def fake_import(name):
        if name == "toto2":
            return fake_toto2
        if name == "torch":
            return SimpleNamespace()
        raise ImportError(name)

    def fake_version(package_name):
        versions = {
            "toto-2": "0.2.0",
            "torch": "2.5.0",
        }
        return versions[package_name]

    monkeypatch.setattr(module.importlib, "import_module", fake_import)
    monkeypatch.setattr(module.metadata, "version", fake_version)

    report = module.check_toto2()

    assert "Toto2Model: ok" in report
    assert "backend toto2: ok" in report


def test_check_backend_rejects_unknown_backend():
    module = load_check_backend_env_module()

    with pytest.raises(ValueError, match="Unknown backend"):
        module.check_backend("unknown")
