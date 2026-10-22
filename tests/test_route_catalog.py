"""Route registration and environment provenance must stay backend-lazy."""

import json
import os
import subprocess
import sys
from pathlib import Path

from tsfm_lab.adapters.routes import ROUTE_DEFINITIONS
from tsfm_lab.runtime.job import ModelRoute
from tsfm_lab.study import provenance


def test_catalog_provenance_uses_selected_backend_and_marks_missing_materials(monkeypatch):
    versions = {"uni2ts": "unit-uni2ts", "gluonts": "unit-gluonts", "toto-2": "unit-toto"}

    def version(name):
        if name not in versions:
            raise provenance.metadata.PackageNotFoundError(name)
        return versions[name]

    monkeypatch.setattr(provenance.metadata, "version", version)
    routes = [ModelRoute("moirai2"), ModelRoute("toto2"), ModelRoute("unregistered")]
    record = provenance.repository_provenance(model_routes=routes)
    assert record["packages"] == versions
    moirai, toto, unknown = record["model_routes"]
    assert moirai["packages"]["uni2ts"] == "unit-uni2ts"
    assert moirai["packages"]["torch"] is None
    assert "chronos-forecasting" not in moirai["packages"]
    assert len(moirai["reference_profiles"]["constraints/moirai2.txt"]) == 64
    assert toto["packages"]["toto-2"] == "unit-toto"
    assert unknown == {"route": routes[-1].to_dict(), "registered": False}
    installed = provenance.route_environment(routes[0], None)
    assert installed["reference_profiles"] == {"constraints/moirai2.txt": None}


def test_all_reference_profiles_exist_and_are_source_hashed():
    root = Path(__file__).parents[1]
    hashes = provenance.source_hashes()
    for definition in ROUTE_DEFINITIONS.values():
        for profile in definition.constraint_profiles:
            assert (root / profile).is_file()
            assert profile in hashes


def test_route_catalog_resolves_profiles_without_backend_imports():
    code = """
import json, sys
from tsfm_lab.adapters.routes import ROUTE_DEFINITIONS
from tsfm_lab.core.registry import FORECASTER_REGISTRY, get_forecaster_capabilities
from tsfm_lab.adapters.capabilities import REGISTERED_ADAPTER_CAPABILITIES
assert set(FORECASTER_REGISTRY) == set(ROUTE_DEFINITIONS) == set(REGISTERED_ADAPTER_CAPABILITIES)
for name, route in ROUTE_DEFINITIONS.items():
    assert FORECASTER_REGISTRY[name] == (route.module, route.class_name)
    get_forecaster_capabilities(name)
assert not any(name in sys.modules for name in ('torch', 'chronos', 'transformers', 'uni2ts', 'toto2', 'timesfm3'))
print(json.dumps(list(ROUTE_DEFINITIONS)))
"""
    result = subprocess.run(
        [sys.executable, "-c", code], check=True, capture_output=True, text=True, env={**os.environ}
    )
    assert set(json.loads(result.stdout)) == set(ROUTE_DEFINITIONS)
