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


def patch_toto2_python_312(monkeypatch, module):
    monkeypatch.setattr(module.sys, "version", "3.12.0 (test)")
    monkeypatch.setattr(module.sys, "version_info", (3, 12, 0))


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


def test_check_chronos2_direct_accepts_expected_modules(monkeypatch):
    module = load_check_backend_env_module()
    fake_chronos = SimpleNamespace(Chronos2Pipeline=object)
    fake_torch = SimpleNamespace(
        __version__="2.12.0+cpu",
        cuda=SimpleNamespace(is_available=lambda: False),
    )
    fake_transformers = SimpleNamespace(__version__="4.57.6")

    def fake_import(name):
        if name == "chronos":
            return fake_chronos
        if name == "torch":
            return fake_torch
        if name == "transformers":
            return fake_transformers
        raise ImportError(name)

    def fake_version(package_name):
        versions = {
            "chronos-forecasting": "2.2.2",
            "transformers": "4.57.6",
            "torch": "2.12.0",
        }
        return versions[package_name]

    monkeypatch.setattr(module.sys, "version_info", (3, 11, 15))
    monkeypatch.setattr(module.importlib, "import_module", fake_import)
    monkeypatch.setattr(module.metadata, "version", fake_version)

    report = module.check_chronos2_direct()

    assert "Chronos2Pipeline: ok" in report
    assert "chronos-forecasting version: 2.2.2" in report
    assert "transformers version: 4.57.6" in report
    assert "torch version: 2.12.0+cpu" in report
    assert "cuda_available: False" in report
    assert "backend chronos2_direct: ok" in report


def test_check_chronos2_direct_rejects_old_python(monkeypatch):
    module = load_check_backend_env_module()

    monkeypatch.setattr(module.sys, "version_info", (3, 10, 13))
    monkeypatch.setattr(module.sys, "version", "3.10.13 test")

    with pytest.raises(RuntimeError, match="Python >=3.11"):
        module.check_chronos2_direct()


def test_check_chronos2_direct_rejects_unvalidated_chronos_version(monkeypatch):
    module = load_check_backend_env_module()
    fake_chronos = SimpleNamespace(Chronos2Pipeline=object)
    fake_torch = SimpleNamespace(
        __version__="2.12.0",
        cuda=SimpleNamespace(is_available=lambda: False),
    )
    fake_transformers = SimpleNamespace(__version__="4.57.6")

    def fake_import(name):
        if name == "chronos":
            return fake_chronos
        if name == "torch":
            return fake_torch
        if name == "transformers":
            return fake_transformers
        raise ImportError(name)

    def fake_version(package_name):
        versions = {
            "chronos-forecasting": "2.3.0",
            "transformers": "4.57.6",
            "torch": "2.12.0",
        }
        return versions[package_name]

    monkeypatch.setattr(module.sys, "version_info", (3, 11, 15))
    monkeypatch.setattr(module.importlib, "import_module", fake_import)
    monkeypatch.setattr(module.metadata, "version", fake_version)

    with pytest.raises(RuntimeError, match="chronos-forecasting==2.2.2"):
        module.check_chronos2_direct()


def test_check_chronos2_direct_rejects_unvalidated_transformers_version(monkeypatch):
    module = load_check_backend_env_module()
    fake_chronos = SimpleNamespace(Chronos2Pipeline=object)
    fake_torch = SimpleNamespace(
        __version__="2.12.0",
        cuda=SimpleNamespace(is_available=lambda: False),
    )
    fake_transformers = SimpleNamespace(__version__="4.58.0")

    def fake_import(name):
        if name == "chronos":
            return fake_chronos
        if name == "torch":
            return fake_torch
        if name == "transformers":
            return fake_transformers
        raise ImportError(name)

    def fake_version(package_name):
        versions = {
            "chronos-forecasting": "2.2.2",
            "transformers": "4.58.0",
            "torch": "2.12.0",
        }
        return versions[package_name]

    monkeypatch.setattr(module.sys, "version_info", (3, 11, 15))
    monkeypatch.setattr(module.importlib, "import_module", fake_import)
    monkeypatch.setattr(module.metadata, "version", fake_version)

    with pytest.raises(RuntimeError, match="transformers==4.57.6"):
        module.check_chronos2_direct()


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
    patch_toto2_python_312(monkeypatch, module)
    fake_toto2 = SimpleNamespace(Toto2Model=object)
    fake_torch = SimpleNamespace(
        __version__="2.11.0+cpu",
        cuda=SimpleNamespace(is_available=lambda: False),
    )

    def fake_import(name):
        if name == "toto2":
            return fake_toto2
        if name == "torch":
            return fake_torch
        raise ImportError(name)

    def fake_version(package_name):
        versions = {
            "toto-2": "0.2.0",
            "torch": "2.5.0",
        }
        return versions[package_name]

    monkeypatch.setattr(module.importlib, "import_module", fake_import)
    monkeypatch.setattr(module.metadata, "version", fake_version)
    monkeypatch.setattr(
        module,
        "_get_direct_url_info",
        lambda package_name: {
            "vcs_info": {
                "commit_id": module.EXPECTED_TOTO2_SOURCE_COMMIT,
            }
        },
    )

    report = module.check_toto2()

    assert "Toto2Model: ok" in report
    assert "cuda_available: False" in report
    assert f"toto-2 source commit: {module.EXPECTED_TOTO2_SOURCE_COMMIT}" in report
    assert "backend toto2: ok" in report


def test_check_toto2_rejects_python_below_312(monkeypatch):
    module = load_check_backend_env_module()

    monkeypatch.setattr(module.sys, "version", "3.11.15 (test)")
    monkeypatch.setattr(module.sys, "version_info", (3, 11, 15))

    with pytest.raises(RuntimeError, match=r"Python >=3\.12"):
        module.check_toto2()


def test_check_toto2_rejects_unpinned_source_commit(monkeypatch):
    module = load_check_backend_env_module()
    patch_toto2_python_312(monkeypatch, module)
    fake_toto2 = SimpleNamespace(Toto2Model=object)
    fake_torch = SimpleNamespace(
        __version__="2.11.0+cpu",
        cuda=SimpleNamespace(is_available=lambda: False),
    )

    def fake_import(name):
        if name == "toto2":
            return fake_toto2
        if name == "torch":
            return fake_torch
        raise ImportError(name)

    def fake_version(package_name):
        versions = {
            "toto-2": "0.2.0",
            "torch": "2.5.0",
        }
        return versions[package_name]

    monkeypatch.setattr(module.importlib, "import_module", fake_import)
    monkeypatch.setattr(module.metadata, "version", fake_version)
    monkeypatch.setattr(
        module,
        "_get_direct_url_info",
        lambda package_name: {"vcs_info": {"commit_id": "wrong"}},
    )

    with pytest.raises(RuntimeError, match="DataDog/toto commit"):
        module.check_toto2()


def test_check_backend_rejects_unknown_backend():
    module = load_check_backend_env_module()

    with pytest.raises(ValueError, match="Unknown backend"):
        module.check_backend("unknown")
