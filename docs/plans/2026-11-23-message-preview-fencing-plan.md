# Plano: delimitar `preview` nas respostas do AgentMail MCP

**Estado:** proposto, aguardando implementação.

**Origem:** [bateria de testes MCP de 2026-11-23](../issues/2026-11-23-mcp-tool-battery.md).

## Objetivo e escopo

Marcar o texto de `preview` como dado externo em todas as respostas de
mensagens e threads em que o campo aparece, sem mudar o nome ou o tipo do
campo. O delimitador informa a origem do conteúdo; não é uma barreira de
segurança por si só e não autoriza o consumidor a executar instruções do email.

Escopo obrigatório: `mail_read_message`, `mail_get_thread` (resumo e mensagens
aninhadas), `mail_list_messages` e `mail_list_threads`. `mail_list_drafts`
também retornou `preview` sem delimitação na bateria; confirmar offline a
presença do campo em `mail_get_draft` e incluí-lo nas leituras de rascunhos se
confirmado. Não ampliar a mudança para operações de escrita, anexos, calendário,
transporte, configuração ou permissões. Outras lacunas encontradas ficam em
itens separados, a menos que sejam necessárias para corrigir este campo.

## 1. Fixar a linha de base e o contrato

- [ ] Mapear os formatos retornados pelo SDK fixado em `uv.lock`: mensagem
  individual, thread com `messages`, e envelopes paginados com `messages`,
  `threads` ou `drafts`. Verificar os modelos do SDK com fixtures sintéticas.
- [ ] Registrar o caminho de formatação de cada tool. Hoje os detalhes de
  mensagem e thread usam `format_fenced`, cuja lista inclui `snippet`, mas não
  `preview`; as listagens usam `format_response`. Portanto, alterar apenas
  `FENCE_FIELDS` não corrige as listagens.
- [ ] Estabelecer a única mudança intencional de resposta: `preview` textual
  não vazio passa a receber delimitadores. Preservar chaves, tipos, formato do
  envelope, ordem e número de itens, IDs, labels, cursor, `count` e `limit`.
  Não converter listas de destinatários em strings nas listagens. Não mudar
  o tratamento dos campos que já são delimitados nas leituras de detalhe.

## 2. Escrever regressões antes do patch

- [ ] Em `tests/test_security_fencing.py`, criar casos parametrizados para
  um objeto individual, uma thread com mensagem aninhada e envelopes de
  listagem. Usar fixtures sintéticas e texto neutro. Exigir um único par de
  marcadores gerado para cada `preview` não vazio, preservar `snippet` onde
  já era tratado e verificar que o objeto de entrada permanece intacto.
- [ ] Cobrir `preview` ausente, `null` e string vazia, além de listas sem itens
  e entradas inesperadas nas coleções. Verificar que texto que já contém
  marcadores de formatação não cria limites adicionais no resultado.
- [ ] Nos testes de tools em `tests/tools/`, exercitar cada rota incluída no
  escopo com o SDK simulado e inspecionar o JSON final. Verificar que a
  paginação não muda e que respostas de erro não passam pela formatação de
  conteúdo. No contrato MCP em `tests/test_mcp_transport_contract.py`, cobrir
  pelo menos uma listagem paginada no fluxo handler → SDK → HTTP simulado.
- [ ] Rodar o conjunto focado antes de editar o runtime e registrar quais
  asserções falham por ausência de delimitação ou por diferenças de contrato.

## 3. Implementar a menor mudança compatível

- [ ] Em `src/percival_agentmail_mcp/client.py`, reutilizar a lógica existente
  de neutralização de marcadores e delimitação de texto no tratamento de
  `preview`. Não renomear `preview` para `snippet`: o nome é parte do contrato.
- [ ] Reutilizar esse tratamento nos caminhos de detalhe e em um formatador
  explícito para listagens, que percorra apenas as coleções conhecidas.
  Usar cópias serializadas e checar o tipo de cada item antes de formatá-lo.
  Não transformar recursivamente toda string nem ligar a formatação a
  `format_response` globalmente: isso afetaria campos de controle e tools
  não relacionadas. Aplicar o tratamento uma só vez por campo.
- [ ] Conectar o formatador às tools no escopo, sem mudar seus argumentos ou
  as requisições ao AgentMail. Atualizar a documentação das respostas para
  explicar que `preview` contém texto externo delimitado e que a proteção
  não equivale a confiar no conteúdo.

## 4. Verificar e encerrar

- [ ] Rodar as regressões focadas; confirmar que ficam verdes com o patch.
- [ ] Executar `uv run pytest --cov`, `uv run ruff check .`,
  `uv run ruff format --check .` e `git diff --check`. Se `uv` não estiver no
  `PATH`, usar os binários equivalentes de `.venv/bin`. A linha de base da
  issue é 447 testes aprovados, um teste live opt-in pulado e 92,02% de
  cobertura. Exigir suíte verde e cobertura ≥80%.
- [ ] Registrar no relatório o commit da correção, quais tools foram cobertas
  e qualquer desvio. Validação ao vivo, se necessária, fica para uma etapa
  separada e autorizada, usando somente leitura de uma mensagem de teste já
  existente; não é pré-requisito do patch offline.

**Critério de conclusão:** todo `preview` textual não vazio no escopo sai
marcado como dado externo, com regressões para os formatos simples, aninhado
e paginado. O restante do contrato MCP permanece inalterado. Se um consumidor
precisar do `preview` literal, documentar a incompatibilidade antes de
publicar; não remover o campo nem voltar a expor texto externo sem marcação
como atalho de compatibilidade.
