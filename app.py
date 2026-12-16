# cmjf_folha.py — Streamlit (adaptação do fp_cmjf.ipynb)
import hashlib
import streamlit as st
import pandas as pd
import plotly.express as px

st.set_page_config(
    page_title="Folha de Pagamento – Câmara Municipal de Juiz de Fora (2025)",
    layout="wide",
    page_icon="🏛️",
)

# ------------------------------------------------------------------
# 0. FORMATAÇÃO PT-BR
# ------------------------------------------------------------------
def moeda(real):
    """Formata valores numéricos como moeda brasileira (R$)."""
    try:
        real = pd.to_numeric(real, errors="coerce")
        if pd.isna(real):
            return real
        return f"R$ {real:_.2f}".replace(".", ",").replace("_", ".")
    except (ValueError, TypeError):
        return real

def pct(valor):
    try:
        return f"{valor:.2f}%".replace(".", ",")
    except (ValueError, TypeError):
        return valor

def limpar_valor_br(valor):
    """Converte '4.868,74' / '*4.868,74' / '* **10.707,01' -> 4868.74."""
    if pd.isna(valor):
        return 0.0
    s = str(valor).strip().replace("*", "").strip()
    s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0

# ------------------------------------------------------------------
# 1. PARSING DA COMPETÊNCIA "mm/aaaa" (13 = 13º salário)
# ------------------------------------------------------------------
def parse_competencia(valor):
    if pd.isna(valor):
        return (None, None, False)
    s = str(valor).strip()
    if "/" not in s:
        return (None, None, False)
    mm, aaaa = s.split("/", 1)
    try:
        mes, ano = int(mm), int(aaaa)
    except ValueError:
        return (None, None, False)
    return (mes, ano, mes == 13)

# ------------------------------------------------------------------
# 2. CLASSIFICAÇÃO POR CATEGORIA (idêntica ao notebook)
# ------------------------------------------------------------------
def classificar_cargo(cargo):
    cargo = str(cargo).upper().strip()
    if "VEREADOR" in cargo:
        return "1. Vereadores (Agentes Políticos)"
    if "ASSESSOR" in cargo or "ASS. DE A. LEG" in cargo or "ASSIS. TÉC. LEG" in cargo:
        return "2. Assessores e Comissionados"
    if "ESTAGIÁRIO" in cargo or "ESTAGIARIO" in cargo:
        return "4. Estagiários"
    if "APOSENTADO" in cargo or "PENSIONISTA" in cargo:
        return "5. Aposentados e Pensionistas"
    if "CEDIDO" in cargo:
        return "6. Cedidos (Outros Órgãos)"
    return "3. Servidores Efetivos e de Carreira"

CORES = {
    "1. Vereadores (Agentes Políticos)":    "#FF4B4B",
    "2. Assessores e Comissionados":        "#FFA500",
    "3. Servidores Efetivos e de Carreira": "#00CC96",
    "4. Estagiários":                       "#636EFA",
    "5. Aposentados e Pensionistas":        "#AB63FA",
    "6. Cedidos (Outros Órgãos)":           "#B0B0B0",
}

# ------------------------------------------------------------------
# 3. CARGA E PREPARAÇÃO
# ------------------------------------------------------------------
@st.cache_data
def carregar_dados(path_csv="fp_cmjf_2025.csv"):
    df = pd.read_csv(path_csv, sep=",", encoding="utf-8")

    # Padroniza nomes de colunas (minúsculas, sem espaço, sem acento)
    df.columns = (
        df.columns.str.strip().str.lower()
          .str.replace(" ", "_")
          .str.replace("ç", "c").str.replace("ã", "a")
          .str.replace("é", "e").str.replace("ê", "e")
          .str.replace("á", "a").str.replace("í", "i")
          .str.replace("ó", "o").str.replace("ú", "u")
    )

    # Coluna de competência vem como "competência" -> "competencia"
    # Coluna de nome vem como "nome"; pode haver "matrícula"
    df["valor_bruto_num"] = df["valor_bruto"].apply(limpar_valor_br)
    df["Categoria"] = df["cargo"].apply(classificar_cargo)

    # Competência -> mes, ano, eh_13
    comp = df["competencia"].apply(parse_competencia)
    df["Mes"]  = comp.apply(lambda t: t[0])
    df["Ano"]  = comp.apply(lambda t: t[1])
    df["Eh13"] = comp.apply(lambda t: t[2])

    return df

# ------------------------------------------------------------------
# 3b. AUXILIAR: localiza coluna por candidatos (com variações)
# ------------------------------------------------------------------
def _col(df, *candidatos):
    """Retorna o primeiro nome de coluna existente entre os candidatos."""
    for c in candidatos:
        if c in df.columns:
            return c
    raise KeyError(
        f"Nenhuma das colunas {candidatos} encontrada. "
        f"Colunas disponíveis: {list(df.columns)}"
    )

# ------------------------------------------------------------------
# 4. ANONIMIZAÇÃO DO TOP 10 (maior salário do ano por servidor)
# ------------------------------------------------------------------
def preparar_top10(df, incluir_13=True, agregacao="max"):
    base = df.copy()

    # Normaliza nomes de colunas para minúsculas sem acento
    base.columns = (
        base.columns.str.strip().str.lower()
            .str.replace(" ", "_")
            .str.replace("ç", "c").str.replace("ã", "a")
            .str.replace("é", "e").str.replace("ê", "e")
            .str.replace("á", "a").str.replace("í", "i")
            .str.replace("ó", "o").str.replace("ú", "u")
    )

    # Detecta colunas essenciais (com variações)
    col_valor = _col(base, "valor_bruto_num", "valor_bruto")
    col_cargo = _col(base, "cargo")
    col_lotac = _col(base, "lotacao", "lotação")
    col_comp  = _col(base, "competencia", "competência")
    col_nome  = _col(base, "nome", "matricula", "matrícula")
    col_ano   = _col(base, "ano")

    if not incluir_13 and "eh13" in base.columns:
        base = base[~base["eh13"]]

    # Identificador anônimo
    base["anon_id"] = base[col_nome].apply(
        lambda x: hashlib.sha256(str(x).strip().encode("utf-8")).hexdigest()[:8]
    )

    if agregacao == "max":
        idx = base.groupby("anon_id")[col_valor].idxmax()
        top = base.loc[idx].copy()
        if col_comp not in top.columns:
            top[col_comp] = (
                top.get("mes", "").astype(str) + "/" + top.get("ano", "").astype(str)
            )
    else:  # sum
        top = (base.groupby("anon_id", as_index=False)
                   .agg({col_valor: "sum",
                         col_cargo: "first",
                         col_lotac: "first",
                         col_ano:   "first"}))
        top[col_comp] = top[col_ano].astype(str) + " (soma)"

    top = top.sort_values(col_valor, ascending=False).reset_index(drop=True)

    # Padroniza nomes de saída para o restante do app
    top = top.rename(columns={
        col_valor: "valor_bruto_num",
        col_cargo: "cargo",
        col_lotac: "lotacao",
        col_comp:  "competencia",
    })
    return top

# ------------------------------------------------------------------
# 5. INTERFACE
# ------------------------------------------------------------------
st.title("🏛️ Quanto custou o Legislativo de JF em 2025?")
st.caption("Fonte: `Portal da Transparência - CMJF`. Valores em R$ 1,00. "
           "Top 10 anonimizado (sem nomes).")

with st.sidebar:
    st.header("Parâmetros do Top 10")
    incluir_13 = st.checkbox("Incluir 13º salário no Top 10", value=True)
    agregacao = st.radio(
        "Se houver mais de um registro no ano:",
        ["max", "sum"],
        format_func=lambda x: "Maior valor do ano (recomendado)" if x == "max"
                              else "Somar todos os registros",
    )

try:
    df = carregar_dados("fp_cmjf_2025.csv")
except FileNotFoundError:
    st.error("Arquivo `fp_cmjf_2025.csv` não encontrado. "
             "Coloque-o no mesmo diretório do app.")
    st.stop()

# ------------------------------------------------------------------
# 6. RESUMO POR CATEGORIA (com contagem de servidores distintos)
# ------------------------------------------------------------------
# Chave de identificação do servidor: prefere matrícula; senão, nome
chave_servidor = "matricula" if "matricula" in df.columns else "nome"

resumo = (
    df.groupby("Categoria")
      .agg(
          Total_Bruto=("valor_bruto_num", "sum"),
          Qtd_Servidores=(chave_servidor, "nunique"),
      )
      .reset_index()
      .sort_values("Categoria")
      .reset_index(drop=True)
)

total_folha = resumo["Total_Bruto"].sum()
resumo["Perc"] = resumo["Total_Bruto"] / total_folha * 100
resumo["Total_Formatado"] = resumo["Total_Bruto"].map(moeda)

# ------------------------------------------------------------------
# 7. KPIs
# ------------------------------------------------------------------
col1, col2, col3, col4 = st.columns(4)
col1.metric("Total da Folha (Bruto)", moeda(total_folha))
col2.metric("Vereadores",
            moeda(resumo[resumo["Categoria"].str.contains("Vereadores")]["Total_Bruto"].sum()))
col3.metric("Assessores/Comissionados",
            moeda(resumo[resumo["Categoria"].str.contains("Assessores")]["Total_Bruto"].sum()))
col4.metric("Servidores de Carreira",
            moeda(resumo[resumo["Categoria"].str.contains("Servidores")]["Total_Bruto"].sum()))

st.divider()

# ------------------------------------------------------------------
# 8. ROSCA
# ------------------------------------------------------------------
st.subheader("Distribuição do custo da folha por categoria")
fig_pie = px.pie(
    resumo, values="Total_Bruto", names="Categoria", hole=0.45,
    color="Categoria", color_discrete_map=CORES,
    title="Distribuição do Custo da Folha por Categoria",
)
fig_pie.update_traces(
    textposition="inside", textinfo="percent+label",
    hovertemplate="<b>%{label}</b><br>Valor: R$ %{value:,.2f}<extra></extra>",
)
fig_pie.update_layout(title_font_size=18, separators=",.")
st.plotly_chart(fig_pie, use_container_width=True)

# ------------------------------------------------------------------
# 9. BARRAS
# ------------------------------------------------------------------
st.subheader("Valor total pago por categoria")
fig_bar = px.bar(
    resumo, x="Categoria", y="Total_Bruto", text="Total_Formatado",
    color="Categoria", color_discrete_map=CORES,
    title="Valor Total Pago por Categoria (R$)",
)
fig_bar.update_layout(showlegend=False, yaxis_title="Valor em R$",
                      xaxis_title="", separators=",.",
                      yaxis_tickformat="R$ ,.2f")
fig_bar.update_traces(textposition="outside")
st.plotly_chart(fig_bar, use_container_width=True)

# ------------------------------------------------------------------
# 10. TABELA DETALHADA (com quantidade de servidores por categoria)
# ------------------------------------------------------------------
st.subheader("Resumo detalhado")
tabela = resumo[["Categoria", "Qtd_Servidores", "Total_Formatado", "Perc"]].copy()

# Converte para string -> alinhamento à esquerda automático e coluna mais estreita
tabela["Qtd_Servidores"] = tabela["Qtd_Servidores"].astype(int).astype(str)

tabela["Perc"] = tabela["Perc"].apply(pct)
tabela.loc[len(tabela)] = [
    "TOTAL GERAL",
    str(int(resumo["Qtd_Servidores"].sum())),
    moeda(total_folha),
    pct(100),
]
tabela.columns = ["Categoria", "Qtd. Servidores", "Total Bruto", "Percentual"]
st.dataframe(tabela, use_container_width=True, hide_index=True)

st.divider()

# ------------------------------------------------------------------
# 11. TOP 10 ANONIMIZADO
# ------------------------------------------------------------------
st.subheader("🔍 Top 10 Maiores Remunerações Brutas (anônimo)")
top10 = preparar_top10(df, incluir_13=incluir_13, agregacao=agregacao).head(10)

# Garante as colunas esperadas (defensivo)
for c in ["cargo", "lotacao", "valor_bruto_num", "competencia"]:
    if c not in top10.columns:
        top10[c] = ""

tabela_top = top10[["cargo", "lotacao", "valor_bruto_num", "competencia"]].copy()
tabela_top.insert(0, "Posição", range(1, len(tabela_top) + 1))
tabela_top["valor_bruto_num"] = tabela_top["valor_bruto_num"].map(moeda)
tabela_top.columns = ["Posição", "Cargo", "Lotação", "Valor Bruto", "Competência"]
st.dataframe(tabela_top, use_container_width=True, hide_index=True)
st.caption("Anonimizado: nomes e matrículas não são exibidos. "
           "`Competência` = mês/ano do maior valor recebido no ano "
           "(`13/aaaa` = 13º salário; `aaaa (soma)` = soma dos registros).")

rotulo = top10["cargo"].astype(str) + " — " + top10["lotacao"].astype(str)
df_graf = top10.assign(Rotulo=rotulo)
fig_top = px.bar(
    df_graf, x="valor_bruto_num", y="Rotulo", orientation="h",
    text="valor_bruto_num", title="Top 10 remunerações brutas (anônimas)",
)
fig_top.update_traces(texttemplate="R$ %{x:,.2f}", textposition="outside")
fig_top.update_layout(
    yaxis={"categoryorder": "total ascending"},
    xaxis_tickformat="R$ ,.2f", separators=",.",
    height=520,
)

# ------------------------------------------------------------------
# 12. CUSTO PER CAPITA — DOIS MÉTODOS
# ------------------------------------------------------------------
st.divider()
st.subheader("💡 Custo per capita do Legislativo de Juiz de Fora (2025)")

# População estimada de Juiz de Fora (IBGE, referência jul/2025)
POPULACAO_JF_2025 = 567_730          # Estimativa IBGE 2025
POPULACAO_JF_CENSO2022 = 540_756     # Censo 2022 (referência alternativa)

# Despesa Orçamentária total do Legislativo em 2025 (Balanço Financeiro)
DESPESA_ORCAMENTARIA_2025 = 61_163_970.30

# Método 1: custo per capita da folha de pagamento (usa total_folha do app)
per_capita_folha = total_folha / POPULACAO_JF_2025

# Método 2: custo per capita da despesa orçamentária total
per_capita_despesa = DESPESA_ORCAMENTARIA_2025 / POPULACAO_JF_2025

# Também calcula com o Censo 2022 para referência
per_capita_folha_censo = total_folha / POPULACAO_JF_CENSO2022
per_capita_despesa_censo = DESPESA_ORCAMENTARIA_2025 / POPULACAO_JF_CENSO2022

# ------------------------------------------------------------------
# 12.1 KPIs lado a lado (estimativa IBGE 2025)
# ------------------------------------------------------------------
c1, c2, c3 = st.columns(3)
c1.metric(
    "Custo per capita — Folha",
    moeda(per_capita_folha),
    help="Total da folha bruta ÷ população estimada (IBGE 2025). "
         "Inclui vereadores, assessores, servidores, estagiários, "
         "aposentados e cedidos."
)
c2.metric(
    "Custo per capita — Despesa Orçamentária",
    moeda(per_capita_despesa),
    help="Despesa Orçamentária total do Legislativo (BF 2025) ÷ população estimada. "
         "Inclui folha, custeio, investimentos e transferências."
)
c3.metric(
    "População estimada (IBGE 2025)",
    f"{POPULACAO_JF_2025:,.0f}".replace(",", ".")
)

# ------------------------------------------------------------------
# 12.2 Comparativo em tabela (dois métodos x duas bases populacionais)
# ------------------------------------------------------------------
st.markdown("**Comparativo dos dois métodos**")

tabela_percapita = pd.DataFrame({
    "Método": [
        "Folha de pagamento (bruta)",
        "Despesa Orçamentária total",
    ],
    "Base IBGE 2025 (567.730 hab.)": [
        moeda(per_capita_folha),
        moeda(per_capita_despesa),
    ],
    "Base Censo 2022 (540.756 hab.)": [
        moeda(per_capita_folha_censo),
        moeda(per_capita_despesa_censo),
    ],
})

st.dataframe(tabela_percapita, use_container_width=True, hide_index=True)

# ------------------------------------------------------------------
# 12.3 Gráfico de barras comparativo
# ------------------------------------------------------------------
df_percapita = pd.DataFrame({
    "Método": ["Folha de pagamento", "Despesa Orçamentária total"],
    "IBGE 2025": [per_capita_folha, per_capita_despesa],
    "Censo 2022": [per_capita_folha_censo, per_capita_despesa_censo],
})

fig_percapita = px.bar(
    df_percapita.melt(id_vars="Método",
                      value_vars=["IBGE 2025", "Censo 2022"],
                      var_name="Base populacional",
                      value_name="Valor"),
    x="Método", y="Valor", color="Base populacional",
    barmode="group", text="Valor",
    title="Custo per capita do Legislativo de Juiz de Fora (2025)",
)
fig_percapita.update_traces(
    texttemplate="R$ %{y:,.2f}", textposition="outside"
)
fig_percapita.update_layout(
    yaxis_tickformat="R$ ,.2f", separators=",.",
    yaxis_title="R$ por habitante/ano",
    xaxis_title="",
    height=450,
)
st.plotly_chart(fig_percapita, use_container_width=True)

# ------------------------------------------------------------------
# 12.4 Nota metodológica
# ------------------------------------------------------------------
st.caption(
    f"**Metodologia**: "
    f"(1) **Folha** = R$ {total_folha:,.2f} ÷ {POPULACAO_JF_2025:,.0f} hab. = "
    f"**{moeda(per_capita_folha)}/hab./ano**. Reflete apenas o custo bruto da folha "
    f"(vereadores, assessores, servidores, estagiários, aposentados e cedidos). "
    f"(2) **Despesa Orçamentária** = R$ {DESPESA_ORCAMENTARIA_2025:,.2f} ÷ "
    f"{POPULACAO_JF_2025:,.0f} hab. = **{moeda(per_capita_despesa)}/hab./ano**. "
    f"Reflete o custo total do Legislativo (folha + custeio + investimentos + "
    f"transferências). "
    f"Para referência, com o Censo 2022 ({POPULACAO_JF_CENSO2022:,.0f} hab.), os valores "
    f"seriam {moeda(per_capita_folha_censo)} e {moeda(per_capita_despesa_censo)}, "
    f"respectivamente. "
    f"Fontes: IBGE (população) e Balanço Financeiro 2025 (despesa orçamentária)."
)
