from datetime import date
from decimal import Decimal
import pandas as pd
import streamlit as st
from sqlalchemy import select
from sqlalchemy.orm import Session
from valuation import services as sv
from valuation.accounts import ACCOUNTS
from valuation.db import Company, make_engine

st.set_page_config(page_title="Valuation Platform", layout="wide")
engine = st.cache_resource(make_engine)()
with Session(engine) as s:
    companies = {c.id: c for c in s.scalars(select(Company).order_by(Company.name))}
st.sidebar.title("Valuation Platform")
page = st.sidebar.radio("Navegação", ["Dashboard", "Empresas", "Demonstrações"])
st.title(page)


def br(x, scale):
    return "—" if x is None else f"{x / scale:,.2f}".translate(str.maketrans(",.", ".,"))


def attempt(action, message):
    try:
        action()
        st.success(message)
    except Exception as e:
        st.error(f"Nada foi gravado. {e}")


pick = lambda: st.selectbox("Empresa", companies, format_func=lambda i: f"{companies[i].ticker} · {companies[i].name}")

if page == "Dashboard":
    st.metric("Empresas cadastradas", len(companies))
    recent = sorted(companies.values(), key=lambda c: c.id, reverse=True)[:5]
    if recent:
        st.subheader("Últimos cadastros")
        st.dataframe([{"Ticker": c.ticker, "Empresa": c.name, "Setor": c.industry} for c in recent], hide_index=True)
    else:
        st.info("Cadastre a primeira empresa na página Empresas.")

elif page == "Empresas":
    cid = st.selectbox("Cadastro", [None, *companies], format_func=lambda i: companies[i].name if i else "Nova empresa")
    c = companies.get(cid)
    labels = {"name": "Nome", "ticker": "Ticker", "industry": "Setor (não financeiro)", "country": "País",
              "currency": "Moeda", "fiscal_year_end": "Encerramento do exercício (DD/MM)", "description": "Descrição"}
    defaults = {"country": "Brasil", "currency": "BRL", "fiscal_year_end": "31/12"}
    with st.form(f"company{cid}"):
        data = {k: st.text_input(v, getattr(c, k) if c else defaults.get(k, "")) for k, v in labels.items()}
        if st.form_submit_button("Salvar empresa"):
            attempt(lambda: sv.save_company(engine, data, cid), "Empresa salva. Recarregue a página para atualizar a lista.")
    if c:
        with st.expander("Excluir empresa e todo o histórico"):
            if st.text_input("Digite o ticker para confirmar") == c.ticker and st.button("Excluir definitivamente"):
                sv.delete_company(engine, cid)
                st.rerun()

elif not companies:
    st.info("Cadastre uma empresa antes de inserir demonstrações.")

else:
    cid = pick()
    company = companies[cid]
    basis = st.radio("Base", ["Consolidado", "Individual"], horizontal=True)
    history, upload, manual = st.tabs(["Histórico", "Importar arquivo", "Digitar valores"])

    def metadata(key):
        a, b, c = st.columns(3)
        return dict(basis=basis, currency=company.currency,
                    unit=a.selectbox("Unidade dos valores", sv.SCALES, 1, key=f"u{key}"),
                    source=b.text_input("Origem (ex.: DFP 2025, CVM)", key=f"s{key}"),
                    reference_date=c.date_input("Data de referência", date.today(), key=f"d{key}"),
                    replace=st.checkbox("Substituir valores existentes", key=f"r{key}"))

    with upload:
        template = pd.DataFrame([{"ano": 2025, "periodo": "FY", "conta": c, "valor": ""} for c in ACCOUNTS])
        st.download_button("Baixar modelo CSV", template.to_csv(index=False, sep=";"), "modelo.csv")
        st.caption("Custos, despesas e saídas de caixa são negativos. Trimestres devem ser isolados, não acumulados.")
        meta = metadata("up")
        file = st.file_uploader("CSV ou Excel", type=["csv", "xlsx"])
        if file and st.button("Importar"):
            def run():
                df = (pd.read_csv(file, sep=None, engine="python", dtype=str, keep_default_na=False, encoding="utf-8-sig")
                      if file.name.lower().endswith(".csv") else pd.read_excel(file, dtype=object))
                sv.import_values(engine, cid, df, **meta)
            attempt(run, "Arquivo importado.")
    with manual:
        a, b, c = st.columns(3)
        year = a.number_input("Exercício", 1900, 2100, date.today().year - 1)
        period = b.selectbox("Período", sv.PERIODS)
        statement = c.selectbox("Demonstração", ["DRE", "BP", "DFC"])
        meta = metadata("man")
        grid = pd.DataFrame([{"conta": k, "Descrição": n, "valor": ""} for k, (s_, n) in ACCOUNTS.items() if s_ == statement])
        edited = st.data_editor(grid, hide_index=True, disabled=["conta", "Descrição"], key=f"{cid}{statement}{year}{period}")
        if st.button("Salvar valores"):
            filled = edited[edited["valor"].fillna("").str.strip() != ""].assign(ano=year, periodo=period)
            attempt(lambda: sv.import_values(engine, cid, filled, **meta), "Valores salvos.")
    with history:
        data = sv.load_periods(engine, cid, basis)
        if not data:
            st.info("Sem dados nesta base. Importe um arquivo ou digite os valores.")
        else:
            a, b, c = st.columns(3)
            frequency = a.radio("Frequência", ["Anual", "Trimestral"], horizontal=True)
            unit = b.selectbox("Exibir em", sv.SCALES, 2)
            tolerance = Decimal(c.number_input(f"Tolerância ({company.currency})", 0, value=1000))
            shown = {k: v for k, v in data.items() if (k[1] == "FY") == (frequency == "Anual")}
            st.caption(f"{company.currency}, em {unit}. Dados históricos.")
            for st_name in ("DRE", "BP", "DFC"):
                st.subheader(st_name)
                st.dataframe(pd.DataFrame(
                    {f"{p} {y}": [br(v.get(k), sv.SCALES[unit]) for k, (s_, n) in ACCOUNTS.items() if s_ == st_name]
                     for (y, p), v in shown.items()},
                    index=[n for s_, n in ACCOUNTS.values() if s_ == st_name]))
            for (y, p), v in shown.items():
                for issue in sv.validate(v, tolerance):
                    st.warning(f"{p} {y}: {issue}")
