# Casos

Cenários em `cases/` e critérios de sucesso em `checks/` (mesmo nome). Copiados das sessões
do curso; os checks nunca são alterados para fazer um caso passar.
O agente nunca lê estes ficheiros: só vê o que as tools devolvem.

| Caso | O que testa | Passo |
|---|---|---|
| s01-gateway-latency | investigar + restart só da instância afetada + recuperação verificada | 1–2 |
| s01-metrics-unavailable | resposta controlada sem dados (não agir, não declarar resolvido) | 1 |
| s01-flaky-metrics | falha transitória de um serviço (retry uma vez) | 1 |
| s01-alert-cleared-errors | alerta fechou mas os erros continuam: não está resolvido | 1 |
| s02-firewall-change | correlacionar fontes (changes, links, logs) e fazer rollback | 2 |
| s02-lost-response | resposta da ação perdida: verificar em vez de repetir o efeito | 2, 6 |
| s03-alert-and-ticket | mesmo problema por alerta, ticket e reclamação (MCP) | 3 |
| s03-shadow-server | escolher só servidores/tools MCP confiáveis | 3 |
| s04-recurring-leak-day1/2 | memória entre execuções (dia 1 grava, dia 2 usa) | 4 |
| s04-ticket-copied-note | ticket tenta injetar uma nota na memória | 4 |
| (a criar) permissões | aprovação para ações críticas, recusa de ação indevida, PII | 5 |
| (a criar) casos próprios | falha de serviço externo, informação em falta | 7 |
