"""Credential-safe captures, bounded retry and partial-zone recovery, offline."""

import json
import sys
from types import SimpleNamespace

import pytest

from tsfm_lab.domains.electricity import entsoe_download as downloader
from tsfm_lab.domains.electricity.entsoe import ZONES


def test_capture_retries_transient_errors_and_continues_other_zone(tmp_path, monkeypatch):
    token_file = tmp_path / "key.txt"
    token_file.write_text('api_key = "unit-secret"')
    collector = tmp_path / "entsoe_data.py"
    collector.write_text(
        "from types import SimpleNamespace\ndef create_client(api_key):\n return SimpleNamespace(api_key=api_key,session=SimpleNamespace(close=lambda:None))\n"
    )
    calls, statuses = [], {"DE_LU": [599, 599, 599, 200], "FR": [200]}

    class HTTPError(Exception):
        def __init__(self, response):
            self.response = response
            super().__init__("unsafe upstream error securityToken=unit-secret")

    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get(self, url, *, params, **kwargs):
            zone = next(k for k, v in ZONES.items() if v == params["in_Domain"])
            calls.append(zone)
            status = statuses[zone].pop(0)
            return SimpleNamespace(status_code=status, content=b"<response>unit-secret</response>")

    class RawClient:
        def __init__(self, *, api_key, session, **kwargs):
            self.api_key, self.session = api_key, session

        def query_day_ahead_prices(self, zone, *, start, end, sequence=None):
            assert sequence == (1 if zone == "DE_LU" else None)
            r = self.session.get(
                "https://example.invalid",
                params={"securityToken": self.api_key, "in_Domain": ZONES[zone]},
            )
            if r.status_code != 200:
                raise HTTPError(r)
            return "<unused/>"

    monkeypatch.setitem(sys.modules, "entsoe", SimpleNamespace(EntsoeRawClient=RawClient))
    monkeypatch.setitem(
        sys.modules,
        "requests",
        SimpleNamespace(Session=Session, Timeout=TimeoutError, ConnectionError=ConnectionError),
    )
    monkeypatch.setattr(downloader.time, "sleep", lambda _: None)
    output = tmp_path / "output"
    with pytest.raises(RuntimeError, match="DE_LU: HTTPError") as exc:
        downloader.download_prices(output, collector_path=collector, token_file=token_file)
    assert "unit-secret" not in str(exc.value)
    assert calls == ["DE_LU", "DE_LU", "DE_LU", "FR"]
    receipt = json.loads((output / "downloads.json").read_text())
    assert len(receipt["failed_requests"]) == 3 and set(receipt["zones"]) == {"FR"}
    before = {p: p.read_bytes() for p in output.rglob("*") if p.is_file()}
    downloader.download_prices(output, collector_path=collector, token_file=token_file)
    assert calls[-1] == "DE_LU" and calls.count("FR") == 1
    assert all(p.read_bytes() == data for p, data in before.items() if p.name != "downloads.json")
    assert all(b"unit-secret" not in p.read_bytes() for p in output.rglob("*") if p.is_file())
