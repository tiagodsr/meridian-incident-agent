# Meridian Incident Agent

Sistema de resposta a incidentes para a Meridian Exchange (bolsa fictícia simulada),
projeto final do curso *Agentic AI*. O agente investiga incidentes, executa mitigações
autorizadas e confirma a recuperação com evidência.

Stack: Python 3.12 + uv, LangGraph / LangChain (OpenAI), Pydantic, MCP
(`langchain-mcp-adapters`), checkpoints SQLite, Langfuse. Interface: CLI.

O simulador (`meridian`) vem do repositório do curso, como dependência pinada
(`gen-ai-course@090dde4`); não é alterado aqui.

## Setup

```bash
uv sync --locked
cp .env.example .env   # preencher OPENAI_API_KEY (e Langfuse, opcional)
```

## Executar

```bash
uv run mia --case cases/s01-gateway-latency.yaml   # um caso, com trace e avaliação
uv run mia --cases-dir cases                       # todos os casos + resumo PASS/FAIL
```

Casos e o que cada um testa: [CASES.md](CASES.md).

## Estado

- [x] Passo 0 — base: dependências, casos, tools de leitura, runner + `meridian.evaluate`
- [ ] Passo 1 — agente baseline (LangGraph) + relatório estruturado + Langfuse
