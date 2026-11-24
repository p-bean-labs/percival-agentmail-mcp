# MCP tool battery — 2026-11-23

**Estado:** encerrada em 2026-11-24. Issue do `preview` corrigida e validada;
histórico original preservado abaixo.

## Summary

Testei o servidor AgentMail MCP em execução, os caminhos de leitura disponíveis
com segurança e a suíte local. Foi confirmado **um issue de segurança**: o campo
`preview` de mensagens é conteúdo externo e chega ao consumidor MCP sem as
fences anti-prompt-injection, embora campos como `subject`, `from`, `to`, `text`
e `html` sejam cercados.

## Issue: `preview` de mensagens não recebe content fence

- **Severidade sugerida:** alta (prompt injection / quebra da fronteira entre
  instrução e dado externo).
- **Área:** `mail_list_messages`, `mail_read_message` e `mail_get_thread`.
- **Reprodução observada:** a leitura da mensagem de teste enviada nesta sessão
  retornou `text` e `html` com os marcadores `EMAIL BODY START/END`, mas retornou
  `preview` sem marcadores. A listagem de mensagens também retornou `preview`
  sem fence.
- **Evidência no código:** `AgentMailClientWrapper.FENCE_FIELDS` em
  `src/percival_agentmail_mcp/client.py` inclui `snippet`, mas não `preview`.
  A resposta real do AgentMail usa a chave `preview`; por isso a proteção por
  nome de campo não alcança esse conteúdo nas leituras de detalhe. As listagens
  usam `format_response`, sem passar por `format_fenced`; adicionar o campo à
  lista de proteção não basta para corrigi-las. `tests/test_security_fencing.py`
  não cobre `preview`. O campo também apareceu sem marcação nas listagens de
  threads e rascunhos.
- **Impacto:** texto controlado pelo remetente — que pode conter instruções
  maliciosas — fica diretamente visível ao modelo em uma resposta de ferramenta,
  sem o delimitador explícito usado pelo servidor para marcar conteúdo não
  confiável.
- **Correção sugerida:** adicionar `preview` aos campos cercados (ou normalizar
  `preview` para `snippet` antes de formatar a resposta) e criar regressão que
  cubra `preview` em payload individual, lista e thread. Validar que a alteração
  não modifica o payload original.

## Testes executados

### Ao vivo, somente leitura

- `mail_get_status`: online; API alcançável.
- `mail_get_version`: versão `0.5.0`.
- `mail_get_inbox_info`: sucesso; nome de exibição configurado `Nano v2 - MCP
  Test`.
- `mail_list_messages`, `mail_read_message`, `mail_list_threads`,
  `mail_get_thread`, `mail_list_drafts`, `mail_list_inbox_events`,
  `mail_get_calendar`, `mail_list_calendar_events` e
  `mail_list_calendar_agenda`: respostas recebidas sem erro.
- A caixa postal não tinha eventos de calendário (`event_count=0`); portanto,
  não havia um `event_id` real para exercitar `mail_get_calendar_event`.
- O remetente observado no email de teste foi `Nano v2 - MCP Test`. A chamada
  de `mail_get_inbox_info` confirmou que esse é o `display_name` atual da inbox;
  o nome não foi acrescentado ao texto redigido da mensagem.

### Offline

- `.venv/bin/pytest --cov`: **447 passed, 1 skipped**, cobertura total
  **92.02%**. O único skip é o teste de integração opt-in que exige
  `AGENTMAIL_LIVE_TEST=1`.
- `.venv/bin/ruff check .`: passou.
- `.venv/bin/ruff format --check .`: passou (54 arquivos).

## Escopo e limitações

Não executei ferramentas mutáveis na bateria: envio/reply/forward, alterações de
inbox, labels, drafts, eventos de calendário, nem operações de remoção. Algumas
podem enviar email, modificar dados existentes ou apagá-los. Os testes offline
cobrem seus caminhos simulados e as validações existentes, mas isso não equivale
a um teste ao vivo de cada operação. Também não baixei anexos existentes para
não acessar conteúdo alheio ao teste. Nenhum dado de inbox, destinatário,
identificador ou conteúdo de mensagens preexistentes foi incluído neste
relatório.

## Encerramento e validação da correção (2026-11-24)

A correção foi implementada e registrada no plano
[`docs/plans/closed/2026-11-23-message-preview-fencing-plan.md`](../../plans/closed/2026-11-23-message-preview-fencing-plan.md).
O plano cobre seis rotas de leitura: `mail_read_message`, `mail_get_thread`,
`mail_list_messages`, `mail_list_threads`, `mail_list_drafts` e
`mail_get_draft`.

- **Suíte offline:** 477 aprovados, 1 teste live opt-in pulado; cobertura
  92,07%. `ruff check`, `ruff format --check` e `git diff --check` passaram.
- **Verificação ao vivo, somente leitura:** servidor 0.5.0 online e API
  alcançável (508 ms no health check). `mail_read_message` e `mail_get_thread`
  retornaram o `preview` da mensagem de teste delimitado como dado externo,
  inclusive no resumo da thread e na mensagem aninhada.
- Não houve teste ao vivo das listagens nem das operações mutáveis. A suíte
  automatizada exercita os caminhos e o contrato paginado offline; operações
  que enviam, alteram ou removem dados não foram repetidas nesta validação.

**Resultado:** issue resolvida para as seis rotas documentadas no plano. A
validação não é uma garantia de ausência de falhas em todas as tools ou
condições de execução.
