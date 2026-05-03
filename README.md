# Dashboard Logístico com IA

Sistema em Python/Streamlit para análise da base `Base Logistica.xlsx`.

## Funcionalidades

- Leitura de Excel
- Tabela de dados na tela
- Gráfico dinâmico com eixo X e eixo Y selecionáveis
- KPIs:
  - Tempo médio de entrega
  - Total de pedidos
  - Atrasos
  - Frete total
  - Frete médio
  - Custo médio por KG
- Filtros:
  - Região
  - UF
  - Marca do veículo
  - Tipo de veículo
  - Status da entrega
  - Período
- IA para responder perguntas como:
  - "Quais são os principais problemas logísticos?"

## Como rodar

1. Instale as dependências:

```bash
pip install -r requirements.txt
```

2. Coloque o arquivo `Base Logistica.xlsx` na mesma pasta do `app.py`.

3. Rode o sistema:

```bash
streamlit run app.py
```

Também é possível subir a base pela lateral do próprio dashboard.

## IA generativa opcional

O app funciona mesmo sem chave de API, usando uma interpretação automática local baseada em regras.

Para usar IA generativa, configure a variável de ambiente:

```bash
set OPENAI_API_KEY=sua_chave_aqui
```

No macOS/Linux:

```bash
export OPENAI_API_KEY=sua_chave_aqui
```

Ou configure em `.streamlit/secrets.toml`:

```toml
OPENAI_API_KEY = "sua_chave_aqui"
```
