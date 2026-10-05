"""Publishing study/worker JSON must not damage an existing file on failure."""

import pytest

from tsfm_lab._internal import durable_io
from tsfm_lab.execution.worker import _write_json_atomic
from tsfm_lab.study.artifacts import write_json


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
