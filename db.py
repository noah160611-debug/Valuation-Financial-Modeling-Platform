from datetime import date
from decimal import Decimal as D
import pandas as pd
import pytest
from valuation import services as sv
from valuation.db import make_engine

META = dict(basis="Consolidado", currency="BRL", unit="milhares", source="teste", reference_date=date(2025, 12, 31))


@pytest.fixture
def engine(tmp_path):
    e = make_engine(f"sqlite:///{tmp_path}/t.db")
    sv.save_company(e, dict(name="Teste", ticker="TST3", industry="Indústria", country="Brasil",
                            currency="BRL", fiscal_year_end="31/12", description=""))
    return e


def frame(*rows):
    return pd.DataFrame(rows, columns=["ano", "periodo", "conta", "valor"])


def test_parse_number():
    assert sv.parse_number("1.234,56") == D("1234.56")
    with pytest.raises(ValueError):
        sv.parse_number("1.234")


def test_scale_and_precision(engine):
    sv.import_values(engine, 1, frame((2025, "FY", "cash", "0,1")), **META)
    assert sv.load_periods(engine, 1, "Consolidado")[2025, "FY"]["cash"] == D("100")


def test_duplicate_rolls_back_whole_import(engine):
    sv.import_values(engine, 1, frame((2025, "FY", "cash", "10")), **META)
    with pytest.raises(ValueError):
        sv.import_values(engine, 1, frame((2024, "FY", "cash", "5"), (2025, "FY", "cash", "20")), **META)
    assert list(sv.load_periods(engine, 1, "Consolidado")) == [(2025, "FY")]


def test_currency_mismatch(engine):
    with pytest.raises(ValueError):
        sv.import_values(engine, 1, frame((2025, "FY", "cash", "1")), **{**META, "currency": "USD"})


def test_balance_inconsistency():
    values = {c: D(0) for c in ["suppliers", "st_debt", "other_cl", "lt_debt", "other_ncl"]}
    values |= {"total_assets": D(100000), "equity": D(90000)}
    assert any("Inconsistência em Ativo total" in i for i in sv.validate(values))
