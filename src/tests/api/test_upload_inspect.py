from __future__ import annotations

import pytest

from src.services import csv_inspect as ci
from src.services.file_storage import LocalFileStorage


def write(tmp_path, text, encoding="utf-8", name="f.csv"):
    p = tmp_path / name
    p.write_bytes(text.encode(encoding))
    return p


def frame(tmp_path, text, **kw):
    p = write(tmp_path, text, **kw)
    enc, sep = ci.sniff(p)
    return ci.read_frame(p, enc, sep), enc, sep


def test_semicolon_and_latin1(tmp_path):
    df, enc, sep = frame(tmp_path, "ngày;chi_tiêu\n01/01/2025;1,5\n02/01/2025;2\n", encoding="latin-1")
    assert sep == ";"
    assert enc != "utf-8" or df.shape[1] == 2
    assert df.shape == (2, 2)


def test_dayfirst_dates_and_types(tmp_path):
    df, _, _ = frame(tmp_path, "date,sales,note\n03-01-2022,10,a\n10-01-2022,20,b\n17-01-2022,30,c\n")
    cols = {c["name"]: c for c in ci.profile(df)}
    assert cols["date"]["dtype"] == "date"
    assert (cols["date"]["min"], cols["date"]["max"]) == ("2022-01-03", "2022-01-17")
    assert cols["sales"]["dtype"] == "number" and cols["sales"]["mean"] == 20
    assert cols["note"]["dtype"] == "text"


def test_missing_counts(tmp_path):
    df, _, _ = frame(tmp_path, "date,x\n2025-01-01,1\n2025-01-02,\n2025-01-03,3\n")
    x = next(c for c in ci.profile(df) if c["name"] == "x")
    assert x["n_missing"] == 1 and x["pct_missing"] == pytest.approx(33.33)


@pytest.mark.parametrize("text, message", [("", "rỗng"), ("solo\n1\n2\n", "một cột"), ("a,b\n", "không có hàng")])
def test_unreadable_files_have_user_messages(tmp_path, text, message):
    p = write(tmp_path, text)
    with pytest.raises(ci.CsvReadError, match=message):
        enc, sep = ci.sniff(p)
        ci.read_frame(p, enc, sep)


def test_suggest_mapping_with_discount_and_competitor():
    cols = [
        {"name": "DATE_DAY", "dtype": "date"},
        {"name": "ALL_PURCHASES_ORIGINAL_PRICE", "dtype": "number"},
        {"name": "ALL_PURCHASES_GROSS_DISCOUNT", "dtype": "number"},
        {"name": "META_FACEBOOK_SPEND", "dtype": "number"},
        {"name": "competitor_spend", "dtype": "number"},
        {"name": "currency", "dtype": "text"},
    ]
    m = ci.suggest_mapping(cols)
    assert m["date"] == "DATE_DAY"
    assert m["revenue"] == "ALL_PURCHASES_ORIGINAL_PRICE"
    assert m["discount"] == "ALL_PURCHASES_GROSS_DISCOUNT"
    assert [c["column"] for c in m["channels"]] == ["META_FACEBOOK_SPEND"]
    assert m["channels"][0]["name"] == "Meta Facebook"
    assert m["saved_at"] is None


def test_suggest_mapping_without_discount():
    m = ci.suggest_mapping([{"name": "date", "dtype": "date"}, {"name": "sales", "dtype": "number"}])
    assert m["discount"] is None and m["revenue"] == "sales" and m["channels"] == []


def test_local_storage_roundtrip_and_escape(tmp_path):
    s = LocalFileStorage(tmp_path)
    key = s.save(7, "../../evil name.csv", b"a,b\n1,2\n")
    assert key.startswith("user_7/") and ".." not in key
    assert s.local_path(key).read_bytes() == b"a,b\n1,2\n"
    s.delete(key)
    assert not s.local_path(key).exists()
    with pytest.raises(ValueError):
        s.local_path("../outside.csv")
