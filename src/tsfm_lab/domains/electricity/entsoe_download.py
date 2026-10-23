"""Capture raw responses through the standalone collector's installed client."""

from __future__ import annotations

import ast
import importlib.util
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from tsfm_lab._internal.canonical import sha256_bytes
from tsfm_lab._internal.durable_io import atomic_write
from tsfm_lab.domains.electricity.entsoe import END, START, ZONES, freeze_protocol, protocol
from tsfm_lab.study.artifacts import read_json, write_json


def read_token(token_file=None):
    """Read a literal assignment without executing a credential file."""
    if token_file is None:
        token = next(
            (
                os.environ[k]
                for k in ("ENTSOE_API_TOKEN", "ENTSOE_API_KEY", "ENTSOE_TOKEN")
                if os.environ.get(k)
            ),
            None,
        )
    else:
        token = None
        try:
            tree = ast.parse(Path(token_file).read_text(encoding="utf-8-sig"))
        except (OSError, SyntaxError):
            raise ValueError(
                "credential file could not be read as literal api_key assignment"
            ) from None
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "api_key" for t in node.targets
            ):
                token = ast.literal_eval(node.value)
    if not isinstance(token, str) or not token.strip():
        raise ValueError(
            "configure ENTSOE_API_TOKEN or a file with api_key = '...' before download"
        )
    return token.strip()


def download_prices(output, *, collector_path, token_file=None, attempts=3):
    """Resume missing zones; keep each request/response and omit credentials."""
    from entsoe import EntsoeRawClient
    import requests

    output = Path(output)
    if type(attempts) is not int or not 1 <= attempts <= 3:
        raise ValueError("download attempts must be between 1 and 3")
    freeze_protocol(output)
    token = read_token(token_file)
    spec = importlib.util.spec_from_file_location("standalone_entsoe_collector", collector_path)
    collector = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(collector)
    base = collector.create_client(api_key=token)
    path = output / "downloads.json"
    receipt = (
        read_json(path)
        if path.exists()
        else {"protocol": protocol()["name"], "zones": {}, "failed_requests": []}
    )
    if receipt["protocol"] != protocol()["name"] or set(receipt["zones"]) - set(ZONES):
        raise ValueError("download receipt belongs to a different protocol")

    class CaptureSession(requests.Session):
        zone = None
        records = None

        def get(self, url, *, params, **kwargs):
            response = super().get(url, params=params, **kwargs)
            # Neither the prepared URL nor response headers are saved: either may
            # carry a credential. Save only the public query and response body.
            relative = f"raw/{self.zone}-{len(list((output / 'raw').glob(self.zone + '-*.xml'))) + 1:03d}.xml"
            data = response.content.replace(token.encode(), b"[REDACTED]")
            atomic_write(output / relative, data)
            record = {
                "path": relative,
                "sha256": sha256_bytes(data),
                "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
                "status_code": response.status_code,
                "query": {k: v for k, v in params.items() if k != "securityToken"},
            }
            self.records.append(record)
            if response.status_code != 200:
                receipt["failed_requests"].append(record)
            write_json(path, receipt)
            return response

    # Upstream debug logging includes API parameters; disable only this logger
    # for the duration of the authenticated calls, then restore its setting.
    loggers = [logging.getLogger(name) for name in ("entsoe.entsoe", "urllib3.connectionpool")]
    disabled = [logger.disabled for logger in loggers]
    for logger in loggers:
        logger.disabled = True
    try:
        with CaptureSession() as session:
            client = EntsoeRawClient(
                api_key=base.api_key, session=session, timeout=60, retry_count=1, retry_delay=0
            )
            failures = []
            for zone in ZONES:
                if zone in receipt["zones"]:
                    continue
                for attempt in range(attempts):
                    session.zone, session.records = zone, []
                    try:
                        client.query_day_ahead_prices(
                            zone,
                            start=START,
                            end=END,
                            sequence=1 if zone == "DE_LU" else None,
                        )
                    except Exception as exc:
                        # requests exceptions may include the credential in a URL.
                        # Retain only the type and continue the other planned zone.
                        for record in session.records:
                            if record not in receipt["failed_requests"]:
                                receipt["failed_requests"].append(record)
                        write_json(path, receipt)
                        response = getattr(exc, "response", None)
                        status = getattr(response, "status_code", None)
                        transient = (
                            status == 429
                            or (status is not None and status >= 500)
                            or isinstance(exc, (requests.Timeout, requests.ConnectionError))
                        )
                        if transient and attempt + 1 < attempts:
                            time.sleep(2)
                            continue
                        failures.append(zone + ": " + type(exc).__name__)
                        break
                    receipt["zones"][zone] = session.records
                    write_json(path, receipt)
                    break
            if failures:
                raise RuntimeError(
                    "ENTSO-E download incomplete ("
                    + "; ".join(failures)
                    + "); inspect retained raw responses"
                )
    finally:
        for logger, setting in zip(loggers, disabled):
            logger.disabled = setting
        base.session.close()
    return receipt
