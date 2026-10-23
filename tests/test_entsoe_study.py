"""Strict raw-price admission, time semantics and bounded study denominator."""

import json

import numpy as np
import pandas as pd
import pytest

from tsfm_lab.domains.electricity.entsoe import (
    END,
    START,
    ZONES,
    admit_prices,
    build_study_config,
    calendar_table,
    freeze_protocol,
    materialize_prices,
    parse_price_xml,
)
from tsfm_lab.domains.electricity.entsoe_download import read_token
from tsfm_lab.study.config import compile_config


def xml(*, curve="A01", points=None, resolution="PT15M", end="2025-10-01T01:00Z"):
    if points is None:
        points = [(1, -20), (2, 10), (3, 10), (4, 20)]
    body = "".join(
        f"<Point><position>{p}</position><price.amount>{v}</price.amount></Point>"
        for p, v in points
    )
    return f"""<Publication_MarketDocument xmlns="urn:example"><type>A44</type><TimeSeries>
<in_Domain.mRID>{ZONES["DE_LU"]}</in_Domain.mRID><out_Domain.mRID>{ZONES["DE_LU"]}</out_Domain.mRID>
<contract_MarketAgreement.type>A01</contract_MarketAgreement.type><auction.type>A01</auction.type>
<classificationSequence_AttributeInstanceComponent.position>1</classificationSequence_AttributeInstanceComponent.position>
<currency_Unit.name>EUR</currency_Unit.name><price_Measure_Unit.name>MWH</price_Measure_Unit.name>
<curveType>{curve}</curveType><Period><timeInterval><start>2025-10-01T00:00Z</start><end>{end}</end></timeInterval>
<resolution>{resolution}</resolution>{body}</Period></TimeSeries></Publication_MarketDocument>""".encode()


def test_xml_and_hourly_view_keep_negative_prices_and_all_four_slots():
    frame = parse_price_xml(xml(), "DE_LU")
    native, hourly, quality = admit_prices(
        [frame],
        "DE_LU",
        start=pd.Timestamp("2025-10-01T00:00Z"),
        end=pd.Timestamp("2025-10-01T01:00Z"),
    )
    assert list(native.price) == [-20, 10, 10, 20]
    assert list(hourly.price) == [5]
    assert quality["negative_intervals_hidden_by_hourly"] == 1
    assert quality["mean_absolute_native_minus_hourly"] == 12.5


def test_variable_blocks_decode_but_fixed_block_gaps_are_not_filled():
    data = parse_price_xml(xml(curve="A03", points=[(1, 5), (3, -1)]), "DE_LU")
    assert list(data.price) == [5, 5, -1, -1]
    with pytest.raises(ValueError, match="missing fixed"):
        parse_price_xml(xml(points=[(1, 5), (3, -1)]), "DE_LU")


@pytest.mark.parametrize("sequence", ["2", "absent"])
def test_de_lu_secondary_or_unidentified_auction_is_rejected(sequence):
    field = b"<classificationSequence_AttributeInstanceComponent.position>1</classificationSequence_AttributeInstanceComponent.position>"
    data = xml().replace(field, field.replace(b">1<", b">2<") if sequence == "2" else b"")
    with pytest.raises(ValueError, match="SDAC sequence 1"):
        parse_price_xml(data, "DE_LU")


def test_mixed_auctions_are_not_deduplicated_or_silently_filtered():
    from xml.etree import ElementTree as ET

    root = ET.fromstring(xml())
    secondary = ET.fromstring(xml().replace(b">1</classification", b">2</classification"))
    root.append(list(secondary)[1])
    with pytest.raises(ValueError, match="SDAC sequence 1"):
        parse_price_xml(ET.tostring(root), "DE_LU")


@pytest.mark.parametrize(
    "data",
    [
        xml(points=[(1, 3), (1, 3)]),
        xml(points=[(1, "NaN"), (2, 2), (3, 3), (4, 4)]),
        xml().replace(b"EUR", b"USD"),
        xml().replace(b"A44", b"A65"),
        xml(curve="A02"),
        xml().replace(ZONES["DE_LU"].encode(), ZONES["FR"].encode()),
        xml(resolution="PT60M", points=[(1, 1)]),
    ],
)
def test_invalid_source_stops_admission(data):
    with pytest.raises(ValueError):
        frame = parse_price_xml(data, "DE_LU")
        admit_prices(
            [frame],
            "DE_LU",
            start=pd.Timestamp("2025-10-01T00:00Z"),
            end=pd.Timestamp("2025-10-01T01:00Z"),
        )


def month_frame():
    times = pd.date_range(START, END, freq="15min", inclusive="left")
    return pd.DataFrame(
        {
            "date": times,
            "end": times + pd.Timedelta(minutes=15),
            "price": np.arange(len(times), dtype=float) % 23 - 10,
            "resolution": "PT15M",
            "curve": "A01",
        }
    )


def test_month_has_745_physical_hours_and_dst_day_has_100_slots(tmp_path):
    native, hourly, quality = admit_prices([month_frame()], "DE_LU")
    assert len(native) == 2980 and len(hourly) == 745
    assert quality["local_day_counts"]["2025-10-26"] == 100
    raw = build_study_config()
    for source in raw["sources"]:
        frame = calendar_table(native if source["frequency"] == "15min" else hourly)
        path = tmp_path / source["path"]
        path.parent.mkdir(exist_ok=True)
        frame.to_csv(path, index=False)
    compiled = compile_config(raw, tmp_path)
    assert compiled.identity_payload()["expected_cells"] == 140
    assert len(compiled.config["comparisons"]) == 4
    # Every paired history is checked by the compiler's require_same_history.


@pytest.mark.parametrize("kind", ["duplicate", "missing", "overlap"])
def test_coverage_defects_are_rejected(kind):
    frame = month_frame()
    if kind == "duplicate":
        frame = pd.concat([frame, frame.iloc[:1]])
    elif kind == "missing":
        frame = frame.iloc[1:]
    else:
        frame.loc[0, "end"] += pd.Timedelta(minutes=15)
    with pytest.raises(ValueError):
        admit_prices([frame], "DE_LU")


def test_protocol_and_raw_responses_cannot_be_replaced(tmp_path):
    freeze_protocol(tmp_path)
    path = tmp_path / "protocol.json"
    raw = json.loads(path.read_text())
    raw["zones"].pop("FR")
    path.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="protocol differs"):
        materialize_prices(tmp_path)


def test_credential_file_is_read_without_execution_or_copy(tmp_path):
    path = tmp_path / "key.txt"
    path.write_text('api_key = "unit-secret"\nraise RuntimeError("do not execute")')
    assert read_token(path) == "unit-secret"
    path.write_text('api_key = "secret-broken')
    with pytest.raises(ValueError, match="credential file") as exc:
        read_token(path)
    assert "secret-broken" not in str(exc.value)
