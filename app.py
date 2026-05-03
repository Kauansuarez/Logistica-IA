import os
import re
from datetime import datetime

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st


st.set_page_config(
    page_title="Dashboard Logístico com IA",
    page_icon="🚚",
    layout="wide"
)


# =========================
# Funções de apoio
# =========================

def converter_data_excel_ou_texto(serie: pd.Series) -> pd.Series:
    """Converte datas vindas do Excel, seja como número serial, texto ou datetime."""
    if pd.api.types.is_datetime64_any_dtype(serie):
        return pd.to_datetime(serie, errors="coerce")

    if pd.api.types.is_numeric_dtype(serie):
        return pd.to_datetime(serie, unit="D", origin="1899-12-30", errors="coerce")

    return pd.to_datetime(serie, dayfirst=True, errors="coerce")


def extrair_data_placa_viagem(valor):
    """
    Extrai data e placa da coluna Viagem.
    Exemplo esperado: 01/01/2018-RIV-3153
    """
    if pd.isna(valor):
        return pd.Series([pd.NaT, np.nan])

    texto = str(valor).strip()
    padrao = r"(?P<data>\d{2}/\d{2}/\d{4})-(?P<placa>[A-Z]{3}-\d{4})"
    match = re.search(padrao, texto)

    if not match:
        return pd.Series([pd.NaT, np.nan])

    data_viagem = pd.to_datetime(match.group("data"), dayfirst=True, errors="coerce")
    placa = match.group("placa")

    return pd.Series([data_viagem, placa])


@st.cache_data
def carregar_dados(arquivo_excel):
    """Lê as quatro abas da base logística e monta uma tabela final consolidada."""
    abas = pd.read_excel(arquivo_excel, sheet_name=None)

    dcliente = abas.get("dCliente")
    dveiculo = abas.get("dVeiculo")
    ffrete = abas.get("fFrete")
    fkm = abas.get("fKmRodado")

    if ffrete is None:
        raise ValueError("A aba obrigatória 'fFrete' não foi encontrada no Excel.")

    df = ffrete.copy()

    # Normaliza a coluna principal de data do frete.
    if "Data" in df.columns:
        df["Data"] = converter_data_excel_ou_texto(df["Data"])

    # Extrai Data_Viagem e Placa da coluna Viagem.
    if "Viagem" in df.columns:
        df[["Data_Viagem", "Placa_Viagem"]] = df["Viagem"].apply(extrair_data_placa_viagem)

    # Junta clientes para obter Cidade e UF.
    if dcliente is not None and "ID Cliente" in df.columns and "ID Cliente" in dcliente.columns:
        df = df.merge(dcliente, on="ID Cliente", how="left")

    # Junta veículos para obter Placa, Marca e Tipo Veículo.
    if dveiculo is not None and "ID Veiculo" in df.columns and "ID Veiculo" in dveiculo.columns:
        df = df.merge(dveiculo, on="ID Veiculo", how="left", suffixes=("", "_Veiculo"))

    # Se a placa oficial não vier da aba dVeiculo, usa a placa extraída da Viagem.
    if "Placa" not in df.columns and "Placa_Viagem" in df.columns:
        df["Placa"] = df["Placa_Viagem"]

    # Cria uma dimensão de região simples baseada na UF.
    if "UF" in df.columns:
        df["Regiao"] = df["UF"].map({
            "AC": "Norte", "AP": "Norte", "AM": "Norte", "PA": "Norte", "RO": "Norte", "RR": "Norte", "TO": "Norte",
            "AL": "Nordeste", "BA": "Nordeste", "CE": "Nordeste", "MA": "Nordeste", "PB": "Nordeste", "PE": "Nordeste",
            "PI": "Nordeste", "RN": "Nordeste", "SE": "Nordeste",
            "DF": "Centro-Oeste", "GO": "Centro-Oeste", "MT": "Centro-Oeste", "MS": "Centro-Oeste",
            "ES": "Sudeste", "MG": "Sudeste", "RJ": "Sudeste", "SP": "Sudeste",
            "PR": "Sul", "RS": "Sul", "SC": "Sul"
        }).fillna("Não informado")
    else:
        df["Regiao"] = "Não informado"

    # Cálculo obrigatório sugerido no enunciado.
    # Caso a base tenha Data Pedido e Data Entrega, usa essas colunas.
    # Como a base anexada não tem essas colunas, usa Data e Data_Viagem.
    if {"Data Pedido", "Data Entrega"}.issubset(df.columns):
        df["Data Pedido"] = converter_data_excel_ou_texto(df["Data Pedido"])
        df["Data Entrega"] = converter_data_excel_ou_texto(df["Data Entrega"])
        df["Tempo_Entrega"] = (df["Data Entrega"] - df["Data Pedido"]).dt.days
    elif {"Data", "Data_Viagem"}.issubset(df.columns):
        df["Tempo_Entrega"] = (df["Data_Viagem"] - df["Data"]).dt.days
    else:
        df["Tempo_Entrega"] = np.nan

    # Evita dias negativos caso haja alguma inconsistência de data.
    df["Tempo_Entrega"] = pd.to_numeric(df["Tempo_Entrega"], errors="coerce")
    df.loc[df["Tempo_Entrega"] < 0, "Tempo_Entrega"] = np.nan

    # Colunas calculadas de diferencial logístico.
    if {"Valor do Frete Líquido", "Peso (KG)"}.issubset(df.columns):
        df["Custo_por_KG"] = df["Valor do Frete Líquido"] / df["Peso (KG)"].replace(0, np.nan)

    if {"Valor do Frete Líquido", "Valor da Mercadoria"}.issubset(df.columns):
        df["Percentual_Frete_Mercadoria"] = (
            df["Valor do Frete Líquido"] / df["Valor da Mercadoria"].replace(0, np.nan)
        ) * 100

    # Junta custos mensais e km rodado por veículo, se a aba existir.
    if fkm is not None and "ID Veiculo" in df.columns and "ID Veiculo" in fkm.columns:
        fkm_aux = fkm.copy()

        if "Mês" in fkm_aux.columns:
            fkm_aux["Mês"] = converter_data_excel_ou_texto(fkm_aux["Mês"])
            fkm_aux["AnoMes"] = fkm_aux["Mês"].dt.to_period("M").astype(str)

        if "Data" in df.columns:
            df["AnoMes"] = df["Data"].dt.to_period("M").astype(str)

        colunas_custo = ["ID Veiculo", "AnoMes", "Km percorridos", "Gasto com Combustível", "Manut.", "Custos Fixos"]
        colunas_custo = [col for col in colunas_custo if col in fkm_aux.columns]

        if {"ID Veiculo", "AnoMes"}.issubset(fkm_aux.columns) and "AnoMes" in df.columns:
            df = df.merge(fkm_aux[colunas_custo], on=["ID Veiculo", "AnoMes"], how="left")

            if {"Gasto com Combustível", "Manut.", "Custos Fixos"}.issubset(df.columns):
                df["Custo_Total_Veiculo"] = (
                    df["Gasto com Combustível"].fillna(0)
                    + df["Manut."].fillna(0)
                    + df["Custos Fixos"].fillna(0)
                )

            if {"Custo_Total_Veiculo", "Km percorridos"}.issubset(df.columns):
                df["Custo_por_KM"] = df["Custo_Total_Veiculo"] / df["Km percorridos"].replace(0, np.nan)

    return df


def aplicar_filtros(df, meta_atraso):
    """Aplica filtros da sidebar."""
    df = df.copy()

    df["Status_Entrega"] = np.where(
        df["Tempo_Entrega"].fillna(0) > meta_atraso,
        "Atrasado",
        "No prazo"
    )

    st.sidebar.header("🔎 Filtros")

    if "Regiao" in df.columns:
        regioes = st.sidebar.multiselect(
            "Região",
            sorted(df["Regiao"].dropna().unique()),
            default=sorted(df["Regiao"].dropna().unique())
        )
        df = df[df["Regiao"].isin(regioes)]

    if "UF" in df.columns:
        ufs = st.sidebar.multiselect(
            "UF",
            sorted(df["UF"].dropna().unique()),
            default=sorted(df["UF"].dropna().unique())
        )
        df = df[df["UF"].isin(ufs)]

    # A base não tem Transportadora. Usa Marca/Tipo Veículo/Placa como filtros logísticos equivalentes.
    if "Marca" in df.columns:
        marcas = st.sidebar.multiselect(
            "Marca do veículo",
            sorted(df["Marca"].dropna().unique()),
            default=sorted(df["Marca"].dropna().unique())
        )
        df = df[df["Marca"].isin(marcas)]

    if "Tipo Veículo" in df.columns:
        tipos = st.sidebar.multiselect(
            "Tipo de veículo",
            sorted(df["Tipo Veículo"].dropna().unique()),
            default=sorted(df["Tipo Veículo"].dropna().unique())
        )
        df = df[df["Tipo Veículo"].isin(tipos)]

    status = st.sidebar.multiselect(
        "Status da entrega",
        ["No prazo", "Atrasado"],
        default=["No prazo", "Atrasado"]
    )
    df = df[df["Status_Entrega"].isin(status)]

    if "Data" in df.columns and df["Data"].notna().any():
        data_min = df["Data"].min().date()
        data_max = df["Data"].max().date()
        intervalo = st.sidebar.date_input(
            "Período",
            value=(data_min, data_max),
            min_value=data_min,
            max_value=data_max
        )

        if isinstance(intervalo, tuple) and len(intervalo) == 2:
            inicio, fim = intervalo
            df = df[(df["Data"].dt.date >= inicio) & (df["Data"].dt.date <= fim)]

    return df


def gerar_resumo_para_ia(df):
    """Cria um resumo numérico compacto para a interpretação inteligente."""
    resumo = {}

    resumo["total_pedidos"] = int(len(df))
    resumo["tempo_medio_entrega"] = float(df["Tempo_Entrega"].mean()) if "Tempo_Entrega" in df.columns else None
    resumo["atrasos"] = int((df["Status_Entrega"] == "Atrasado").sum()) if "Status_Entrega" in df.columns else 0

    if "Valor do Frete Líquido" in df.columns:
        resumo["frete_total"] = float(df["Valor do Frete Líquido"].sum())
        resumo["frete_medio"] = float(df["Valor do Frete Líquido"].mean())

    if "Custo_por_KG" in df.columns:
        resumo["custo_kg_medio"] = float(df["Custo_por_KG"].mean())

    if "Custo_por_KM" in df.columns:
        resumo["custo_km_medio"] = float(df["Custo_por_KM"].mean())

    if "UF" in df.columns:
        resumo["ufs_com_mais_entregas"] = df["UF"].value_counts().head(5).to_dict()

    if "Tipo Veículo" in df.columns:
        resumo["tipos_veiculo_mais_usados"] = df["Tipo Veículo"].value_counts().head(5).to_dict()

    if "Marca" in df.columns:
        resumo["marcas_mais_usadas"] = df["Marca"].value_counts().head(5).to_dict()

    if {"UF", "Valor do Frete Líquido"}.issubset(df.columns):
        resumo["maior_frete_medio_por_uf"] = (
            df.groupby("UF")["Valor do Frete Líquido"]
            .mean()
            .sort_values(ascending=False)
            .head(5)
            .round(2)
            .to_dict()
        )

    if {"Tipo Veículo", "Custo_por_KG"}.issubset(df.columns):
        resumo["maior_custo_kg_por_tipo"] = (
            df.groupby("Tipo Veículo")["Custo_por_KG"]
            .mean()
            .sort_values(ascending=False)
            .head(5)
            .round(2)
            .to_dict()
        )

    return resumo


def interpretar_com_regras(pergunta, df):
    """IA simples baseada em regras: interpreta os principais gargalos da base filtrada."""
    resumo = gerar_resumo_para_ia(df)

    total = resumo.get("total_pedidos", 0)
    atrasos = resumo.get("atrasos", 0)
    perc_atrasos = (atrasos / total * 100) if total else 0

    problemas = []

    if perc_atrasos > 20:
        problemas.append(
            f"alto volume de atrasos: {atrasos} pedidos atrasados, equivalente a {perc_atrasos:.2f}% do total filtrado"
        )
    elif atrasos > 0:
        problemas.append(
            f"existem atrasos pontuais: {atrasos} pedidos acima da meta definida, equivalente a {perc_atrasos:.2f}%"
        )
    else:
        problemas.append(
            "não foram encontrados atrasos com a meta atual; ajuste a meta de dias na lateral para testar outro cenário"
        )

    if "maior_frete_medio_por_uf" in resumo and resumo["maior_frete_medio_por_uf"]:
        top_uf = next(iter(resumo["maior_frete_medio_por_uf"].items()))
        problemas.append(
            f"o maior frete médio aparece na UF {top_uf[0]}, com média aproximada de R$ {top_uf[1]:,.2f}"
        )

    if "maior_custo_kg_por_tipo" in resumo and resumo["maior_custo_kg_por_tipo"]:
        top_tipo = next(iter(resumo["maior_custo_kg_por_tipo"].items()))
        problemas.append(
            f"o tipo de veículo com maior custo médio por kg é {top_tipo[0]}, com cerca de R$ {top_tipo[1]:,.2f}/kg"
        )

    if "ufs_com_mais_entregas" in resumo and resumo["ufs_com_mais_entregas"]:
        uf_mais = next(iter(resumo["ufs_com_mais_entregas"].items()))
        problemas.append(
            f"a maior concentração de entregas está em {uf_mais[0]}, com {uf_mais[1]} registros; isso pode indicar dependência operacional nessa região"
        )

    resposta = "### Interpretação da IA\n\n"
    resposta += "Com base nos dados filtrados, os principais pontos de atenção são:\n\n"

    for item in problemas:
        resposta += f"- {item}.\n"

    resposta += "\n### Recomendações\n"
    resposta += (
        "- revisar regiões com frete médio mais alto;\n"
        "- comparar o desempenho por tipo de veículo;\n"
        "- acompanhar pedidos acima da meta de dias;\n"
        "- investigar veículos ou placas com custo por kg ou custo por km elevado;\n"
        "- usar filtros por UF, região e tipo de veículo para localizar gargalos específicos."
    )

    return resposta


def interpretar_com_openai(pergunta, df):
    """
    Usa IA generativa se houver chave OPENAI_API_KEY.
    Caso contrário, cai automaticamente na interpretação local por regras.
    """
    api_key = os.getenv("OPENAI_API_KEY") or st.secrets.get("OPENAI_API_KEY", None)

    if not api_key:
        return interpretar_com_regras(pergunta, df)

    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        resumo = gerar_resumo_para_ia(df)

        prompt = f"""
Você é um analista de logística.
Responda em português, de forma objetiva e profissional.

Pergunta do usuário:
{pergunta}

Resumo da base filtrada:
{resumo}

Explique:
1. principais problemas logísticos;
2. evidências nos dados;
3. recomendações práticas.
"""

        resposta = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "Você interpreta dados logísticos e gera recomendações práticas."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )

        return resposta.choices[0].message.content

    except Exception as erro:
        return (
            "Não foi possível usar a IA generativa. "
            "Abaixo está a análise automática local.\n\n"
            f"Erro técnico: {erro}\n\n"
            + interpretar_com_regras(pergunta, df)
        )


# =========================
# Interface
# =========================

st.title("🚚 Dashboard Logístico com IA")
st.write(
    "Sistema em Python para leitura de Excel, tabela de dados, gráficos dinâmicos, KPIs, filtros "
    "e interpretação automática dos problemas logísticos."
)

st.sidebar.header("📁 Base de dados")
arquivo = st.sidebar.file_uploader("Envie a base Excel", type=["xlsx"])

arquivo_padrao = "Base Logistica.xlsx"

try:
    if arquivo is not None:
        df_original = carregar_dados(arquivo)
    elif os.path.exists(arquivo_padrao):
        df_original = carregar_dados(arquivo_padrao)
    else:
        st.warning("Envie o arquivo Excel pela lateral ou coloque 'Base Logistica.xlsx' na mesma pasta do app.")
        st.stop()
except Exception as erro:
    st.error(f"Erro ao carregar a base: {erro}")
    st.stop()


st.sidebar.header("⏱️ Regra de atraso")
meta_atraso = st.sidebar.number_input(
    "Meta máxima de entrega em dias",
    min_value=0,
    max_value=60,
    value=2,
    step=1,
    help="Pedidos com Tempo_Entrega acima desta meta serão classificados como Atrasado."
)

df = aplicar_filtros(df_original, meta_atraso)

if df.empty:
    st.warning("Nenhum dado encontrado com os filtros atuais.")
    st.stop()


# =========================
# KPIs
# =========================

st.subheader("📌 Indicadores principais")

total_pedidos = len(df)
tempo_medio = df["Tempo_Entrega"].mean() if "Tempo_Entrega" in df.columns else np.nan
total_atrasos = int((df["Status_Entrega"] == "Atrasado").sum()) if "Status_Entrega" in df.columns else 0
percentual_atrasos = (total_atrasos / total_pedidos * 100) if total_pedidos else 0

col1, col2, col3, col4 = st.columns(4)

col1.metric("Total de pedidos", f"{total_pedidos:,}".replace(",", "."))
col2.metric("Tempo médio de entrega", round(tempo_medio, 2) if pd.notna(tempo_medio) else "N/D")
col3.metric("Atrasos", f"{total_atrasos:,}".replace(",", "."))
col4.metric("% de atrasos", f"{percentual_atrasos:.2f}%")

if "Valor do Frete Líquido" in df.columns:
    col5, col6, col7 = st.columns(3)

    col5.metric("Frete total", f"R$ {df['Valor do Frete Líquido'].sum():,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
    col6.metric("Frete médio", f"R$ {df['Valor do Frete Líquido'].mean():,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))

    if "Custo_por_KG" in df.columns:
        col7.metric("Custo médio por KG", f"R$ {df['Custo_por_KG'].mean():,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))


# =========================
# Tabela
# =========================

st.subheader("📋 Tabela de dados")

colunas_prioritarias = [
    "Data", "Data_Viagem", "ID Cliente", "Cidade", "UF", "Regiao",
    "ID Veiculo", "Placa", "Marca", "Tipo Veículo",
    "Numero Documento Fiscal", "Viagem",
    "Valor do Frete Líquido", "Peso (KG)", "Valor da Mercadoria",
    "Tempo_Entrega", "Status_Entrega", "Custo_por_KG", "Percentual_Frete_Mercadoria",
    "Km percorridos", "Custo_por_KM"
]

colunas_exibicao = [col for col in colunas_prioritarias if col in df.columns]
st.dataframe(df[colunas_exibicao], use_container_width=True, height=420)


# =========================
# Gráfico dinâmico
# =========================

st.subheader("📊 Gráfico dinâmico")

colunas_categoricas = [
    col for col in df.columns
    if df[col].dtype == "object" or col in ["UF", "Regiao", "Cidade", "Marca", "Tipo Veículo", "Placa", "Status_Entrega"]
]

colunas_numericas = df.select_dtypes(include=[np.number]).columns.tolist()

x_default = "Regiao" if "Regiao" in colunas_categoricas else colunas_categoricas[0]
y_default = "Numero Documento Fiscal" if "Numero Documento Fiscal" in colunas_numericas else colunas_numericas[0]

graf_col1, graf_col2, graf_col3 = st.columns(3)

eixo_x = graf_col1.selectbox("Eixo X", colunas_categoricas, index=colunas_categoricas.index(x_default))
eixo_y = graf_col2.selectbox("Eixo Y", colunas_numericas, index=colunas_numericas.index(y_default))
agregacao = graf_col3.selectbox("Agregação", ["Contagem", "Soma", "Média", "Máximo", "Mínimo"])

if agregacao == "Contagem":
    grafico = df.groupby(eixo_x, dropna=False).size().reset_index(name="Quantidade")
    eixo_y_plot = "Quantidade"
elif agregacao == "Soma":
    grafico = df.groupby(eixo_x, dropna=False)[eixo_y].sum().reset_index()
    eixo_y_plot = eixo_y
elif agregacao == "Média":
    grafico = df.groupby(eixo_x, dropna=False)[eixo_y].mean().reset_index()
    eixo_y_plot = eixo_y
elif agregacao == "Máximo":
    grafico = df.groupby(eixo_x, dropna=False)[eixo_y].max().reset_index()
    eixo_y_plot = eixo_y
else:
    grafico = df.groupby(eixo_x, dropna=False)[eixo_y].min().reset_index()
    eixo_y_plot = eixo_y

grafico = grafico.sort_values(eixo_y_plot, ascending=False).head(20)

fig = px.bar(
    grafico,
    x=eixo_x,
    y=eixo_y_plot,
    text_auto=True,
    title=f"{agregacao} de {eixo_y} por {eixo_x}"
)

fig.update_layout(xaxis_title=eixo_x, yaxis_title=eixo_y_plot)
st.plotly_chart(fig, use_container_width=True)


# =========================
# Gráficos prontos
# =========================

st.subheader("📍 Análises rápidas")

a1, a2 = st.columns(2)

if "Regiao" in df.columns:
    entregas_regiao = df.groupby("Regiao").size().reset_index(name="Entregas")
    fig_regiao = px.pie(entregas_regiao, names="Regiao", values="Entregas", title="Entregas por região")
    a1.plotly_chart(fig_regiao, use_container_width=True)

if {"UF", "Valor do Frete Líquido"}.issubset(df.columns):
    frete_uf = (
        df.groupby("UF")["Valor do Frete Líquido"]
        .mean()
        .reset_index()
        .sort_values("Valor do Frete Líquido", ascending=False)
        .head(10)
    )
    fig_frete = px.bar(frete_uf, x="UF", y="Valor do Frete Líquido", text_auto=True, title="Top 10 UFs por frete médio")
    a2.plotly_chart(fig_frete, use_container_width=True)


# =========================
# IA
# =========================

st.subheader("🤖 IA para interpretar os dados")

st.info(
    "Digite uma pergunta sobre os dados. Exemplo: "
    "'Quais são os principais problemas logísticos?'"
)

pergunta = st.text_input(
    "Pergunta",
    value="Quais são os principais problemas logísticos?"
)

if st.button("Analisar com IA"):
    with st.spinner("Gerando interpretação..."):
        resposta = interpretar_com_openai(pergunta, df)
        st.markdown(resposta)


# =========================
# Observações técnicas
# =========================

with st.expander("ℹ️ Observações sobre a base anexada"):
    st.write(
        """
        A base anexada possui as abas `dCliente`, `dVeiculo`, `fFrete` e `fKmRodado`.

        Como não existem colunas explícitas chamadas `Data Pedido`, `Data Entrega`,
        `Status da entrega` ou `Transportadora`, o sistema cria campos equivalentes:

        - `Data_Viagem`: extraída da coluna `Viagem`;
        - `Placa_Viagem`: extraída da coluna `Viagem`;
        - `Tempo_Entrega`: calculado por `Data_Viagem - Data`;
        - `Status_Entrega`: criado com base na meta de dias definida na lateral;
        - `Regiao`: calculada a partir da UF;
        - `Custo_por_KG`: frete líquido dividido pelo peso;
        - `Percentual_Frete_Mercadoria`: frete líquido sobre valor da mercadoria;
        - `Custo_por_KM`: custo total do veículo dividido pelos km percorridos, quando disponível.
        """
    )
