import re
from decimal import Decimal, InvalidOperation
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session
from .accounts import ACCOUNTS, CHECKS
from .db import Company, Period, Source, Value

SCALES = {"unidades": 1, "milhares": 1_000, "milhões": 1_000_000}
PERIODS = ["FY", "1T", "2T", "3T", "4T"]


def parse_number(raw) -> Decimal:
    """Aceita número do Excel, 1234.56 ou 1.234,56. Recusa texto ambíguo como 1.234."""
    if isinstance(raw, str):
        text = raw.strip().replace(" ", "")
        if "," in text:
            if not re.fullmatch(r"-?(\d+|\d{1,3}(\.\d{3})+),\d+", text):
                raise ValueError(f"número inválido: {raw}")
            text = text.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", text):
            raise ValueError(f"número ambíguo: {raw} (use 1234 ou 1.234,00)")
    else:
        text = str(raw)
    try:
        number = Decimal(text)
    except InvalidOperation:
        raise ValueError(f"número inválido: {raw!r}") from None
    if not number.is_finite():
        raise ValueError("valor vazio ou não numérico")
    return number


def save_company(engine, data: dict, company_id=None):
    data = {k: v.strip() for k, v in data.items()}
    data["ticker"], data["currency"] = data["ticker"].upper(), data["currency"].upper()
    missing = [k for k, v in data.items() if not v and k != "description"]
    if missing:
        raise ValueError(f"campos obrigatórios vazios: {', '.join(missing)}")
    with Session(engine) as s, s.begin():
        if s.scalar(select(Company).where(Company.ticker == data["ticker"], Company.id != (company_id or 0))):
            raise ValueError("ticker já cadastrado")
        company = s.get(Company, company_id) if company_id else Company()
        if company_id and company.periods and company.currency != data["currency"]:
            raise ValueError("a moeda não pode mudar: já há dados financeiros")
        for key, value in data.items():
            setattr(company, key, value)
        s.add(company)


def delete_company(engine, company_id):
    with Session(engine) as s, s.begin():
        s.delete(s.get(Company, company_id))


def import_values(engine, company_id, df, *, basis, currency, unit, source, reference_date, replace=False):
    """Importação atômica. Colunas: ano, periodo, conta, valor. Retorna o total gravado."""
    if not source.strip():
        raise ValueError("informe a origem dos dados")
    df = df.rename(columns=lambda c: str(c).strip().lower())
    if not {"ano", "periodo", "conta", "valor"} <= set(df.columns) or df.empty:
        raise ValueError("o arquivo precisa das colunas ano, periodo, conta, valor e de ao menos uma linha")
    rows, errors = {}, []
    for line, r in enumerate(df.to_dict("records"), start=2):
        try:
            year, period, code = int(str(r["ano"])), str(r["periodo"]).strip().upper(), str(r["conta"]).strip()
            if not 1900 <= year <= 2100 or period not in PERIODS or code not in ACCOUNTS:
                raise ValueError("ano, período ou conta desconhecidos")
            if (year, period, code) in rows:
                raise ValueError("registro duplicado no arquivo")
            rows[year, period, code] = parse_number(r["valor"]) * SCALES[unit]
        except ValueError as e:
            errors.append(f"linha {line}: {e}")
    if errors:
        raise ValueError("; ".join(errors[:10]))
    with Session(engine) as s, s.begin():
        if s.get(Company, company_id).currency != currency:
            raise ValueError("moeda incompatível com a da empresa")
        src = Source(description=source.strip(), reference_date=reference_date, unit=unit)
        s.add(src)
        s.flush()
        for (year, period, code), amount in rows.items():
            key = dict(company_id=company_id, year=year, period=period, basis=basis)
            p = s.scalar(select(Period).filter_by(**key))
            if not p:
                p = Period(**key, currency=currency)
                s.add(p)
                s.flush()
            old = s.scalar(select(Value).filter_by(period_id=p.id, account_code=code))
            if old and not replace:
                raise ValueError(f"{year} {period} {code} já existe; marque 'substituir' para alterar")
            if old:
                old.amount, old.source_id = amount, src.id
            else:
                s.add(Value(period_id=p.id, account_code=code, amount=amount, source_id=src.id))
    return len(rows)


def load_periods(engine, company_id, basis):
    """{(ano, período): {conta: Decimal}}"""
    with Session(engine) as s:
        periods = s.scalars(select(Period).filter_by(company_id=company_id, basis=basis)
                            .order_by(Period.year, Period.period))
        return {(p.year, p.period): {v.account_code: v.amount for v in p.values} for p in periods}


def validate(values: dict, tolerance=Decimal("1000")):
    """Confere as identidades das demonstrações presentes em um período."""
    issues = []
    present = {ACCOUNTS[c][0] for c in values}
    for statement in ("DRE", "BP", "DFC"):
        missing = [n for c, (st, n) in ACCOUNTS.items() if st == statement and c not in values]
        if statement not in present:
            issues.append(f"{statement} ausente")
        elif missing:
            issues.append(f"{statement} incompleta: {', '.join(missing)}")
    for target, parts in CHECKS:
        if target in values and all(p in values for p in parts):
            diff = values[target] - sum(values[p] for p in parts)
            if abs(diff) > tolerance:
                issues.append(f"Inconsistência em {ACCOUNTS[target][1]} "
                              f"(parcelas: {', '.join(parts)}): diferença de {diff:,.2f}")
    return issues
