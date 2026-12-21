"""Plano de contas. Sinais: receitas e ativos positivos; custos, despesas e saídas de caixa negativos."""
_GROUPS = {
    "DRE": "gross_revenue:Receita bruta|deductions:Deduções e impostos sobre vendas|net_revenue:Receita líquida|"
           "cogs:CPV (sem D&A)|gross_profit:Lucro bruto|opex:Despesas operacionais (sem D&A)|ebitda:EBITDA|"
           "da:Depreciação e amortização|ebit:EBIT|financial_result:Resultado financeiro|ebt:Lucro antes dos impostos|"
           "taxes:IR e CSLL|net_income:Lucro líquido",
    "BP": "cash:Caixa e equivalentes|receivables:Contas a receber|inventory:Estoques|other_ca:Outros ativos circulantes|"
          "other_nca:Outros ativos não circulantes|ppe:Imobilizado|intangibles:Intangível|total_assets:Ativo total|"
          "suppliers:Fornecedores|st_debt:Empréstimos de curto prazo|other_cl:Outros passivos circulantes|"
          "lt_debt:Dívidas de longo prazo|other_ncl:Outros passivos não circulantes|"
          "equity:Patrimônio líquido (inclui não controladores)",
    "DFC": "cfo:Fluxo de caixa operacional|capex:CapEx|asset_deals:Aquisições e alienações de ativos|"
           "debt_raised:Empréstimos captados|debt_repaid:Amortização de dívidas|dividends:Dividendos e JCP|"
           "other_cash:Outros fluxos e variação cambial|cash_change:Variação de caixa",
}
ACCOUNTS = {code: (st, name) for st, text in _GROUPS.items()
            for code, name in (item.split(":") for item in text.split("|"))}

# (conta conferida, parcelas que devem somar o valor dela)
CHECKS = [
    ("net_revenue", ["gross_revenue", "deductions"]),
    ("gross_profit", ["net_revenue", "cogs"]),
    ("ebitda", ["gross_profit", "opex"]),
    ("ebit", ["ebitda", "da"]),
    ("ebt", ["ebit", "financial_result"]),
    ("net_income", ["ebt", "taxes"]),
    ("total_assets", ["cash", "receivables", "inventory", "other_ca", "other_nca", "ppe", "intangibles"]),
    ("total_assets", ["suppliers", "st_debt", "other_cl", "lt_debt", "other_ncl", "equity"]),
    ("cash_change", ["cfo", "capex", "asset_deals", "debt_raised", "debt_repaid", "dividends", "other_cash"]),
]
