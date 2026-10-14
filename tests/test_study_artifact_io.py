"""Publishing study/worker JSON must not damage an existing file on failure."""

import io
import tarfile

import pytest
import math
import pandas as pd

from tsfm_lab._internal import durable_io
from tsfm_lab.execution.worker import _write_json_atomic
from tsfm_lab.study.artifacts import read_json, verify_manifest, write_json, write_manifest
from tsfm_lab.study.bundle import verify_bundle
from tsfm_lab.study.source import load_source


@pytest.mark.parametrize("writer,newline", [(write_json, b"\n"), (_write_json_atomic, b"")])
def test_atomic_json_failure_keeps_previous_bytes_and_cleans_temporary_file(
    tmp_path, monkeypatch, writer, newline
):
    path = tmp_path / "record.json"
    previous = b'{"previous":"complete"}'
    path.write_bytes(previous)

    def fail_publish(*args):
        raise OSError("injected publication failure")

    with monkeypatch.context() as patch:
        patch.setattr(durable_io.os, "replace", fail_publish)
        with pytest.raises(OSError, match="injected publication failure"):
            writer(path, {"new": "中"})
    assert path.read_bytes() == previous
    assert set(tmp_path.iterdir()) == {path}
    writer(path, {"new": "中"})
    assert path.read_bytes() == b'{"new":"\\u4e2d"}' + newline
    assert set(tmp_path.iterdir()) == {path}


def test_manifest_uses_portable_nested_paths_and_rejects_changed_bytes(tmp_path):
    nested = tmp_path / "runtime" / "run" / "events" / "event.json"
    write_json(nested, {"event": "saved"})
    write_manifest(tmp_path)
    manifest = read_json(tmp_path / "manifest.json")
    assert set(manifest) == {"runtime/run/events/event.json"}
    verify_manifest(tmp_path)
    nested.write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum mismatch"):
        verify_manifest(tmp_path)


def test_cyclic_calendar_preserves_v1_values_without_platform_trigonometry(tmp_path, monkeypatch):
    from tsfm_lab.study import source

    dates = pd.date_range("2025-01-06", periods=168, freq="h")
    pd.DataFrame({"date": dates, "target": range(168)}).to_csv(tmp_path / "data.csv", index=False)

    def platform_trig(*args):
        pytest.fail("platform trigonometry must not determine a persisted calendar identity")

    monkeypatch.setattr(source.np, "sin", platform_trig)
    monkeypatch.setattr(source.np, "cos", platform_trig)
    frame, _, _ = load_source(
        {
            "source_id": "data",
            "path": "data.csv",
            "time_column": "date",
            "frequency": "h",
            "calendar": ["hour", "weekday"],
        },
        tmp_path,
    )
    assert frame.loc[3, "hour_sin"] == 0.7071067811865475
    assert frame.loc[16, "hour_sin"] == -0.8660254037844384
    for component, indices, period in (("hour", dates.hour, 24), ("weekday", dates.dayofweek, 7)):
        for suffix, function in (("sin", math.sin), ("cos", math.cos)):
            expected = [function(2 * math.pi * index / period) for index in indices]
            source.np.testing.assert_allclose(frame[f"{component}_{suffix}"], expected, atol=2e-15)


@pytest.mark.parametrize(
    "name",
    ["../escape.json", "/absolute.json", "C:/escape.json", "C:escape.json", r"..\escape.json"],
)
def test_bundle_rejects_paths_that_escape_on_either_platform(tmp_path, name):
    bundle = tmp_path / "unsafe.tar.gz"
    with tarfile.open(bundle, "w:gz") as archive:
        entry = tarfile.TarInfo(name)
        entry.size = 2
        archive.addfile(entry, io.BytesIO(b"{}"))
    with pytest.raises(ValueError, match="relative regular-file paths"):
        verify_bundle(bundle)
