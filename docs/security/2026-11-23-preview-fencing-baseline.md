# Linha de base e contrato — delimitar `preview` nas respostas do AgentMail MCP

**Escopo:** etapa 1 do plano
[`docs/plans/closed/2026-11-23-message-preview-fencing-plan.md`](../plans/closed/2026-11-23-message-preview-fencing-plan.md).
Trabalho **offline**: nenhuma chamada à API do AgentMail, nenhuma caixa postal
real, nenhuma credencial ou identificador de inbox. As fixtures são sintéticas e
vivem apenas no processo de verificação.

**Estado:** linha de base e contrato fixados. Nenhum arquivo de runtime foi
alterado nesta etapa; a mudança de comportamento vem nas etapas 2 e 3.

## 1. SDK fixado

| Item | Valor |
|---|---|
| SDK | `agentmail` **2.0.26** (wheel em `uv.lock`) |
| Ambiente de verificação | `.venv` do repositório, Python 3.12, pydantic 2.13.4 |
| Fontes dos modelos | `.venv/lib/python3.12/site-packages/agentmail/` |

## 2. Formatos devolvidos pelo SDK

Mapeados com fixtures sintéticas construídas a partir dos modelos reais do
wheel 2.0.26 (`Message`, `MessageItem`, `Thread`, `ThreadItem`, `Draft`,
`DraftItem` e os três envelopes de listagem).

| Modelo | Devolvido por | `preview` | Observações |
|---|---|---|---|
| `Message` | `inboxes.messages.get` | `Optional[str]` | Traz `text`, `html`, `extracted_text`, `attachments` |
| `MessageItem` | `inboxes.messages.list` | `Optional[str]` | Sem `text`/`html`: o `preview` é o único excerto do corpo |
| `Thread` | `inboxes.threads.get` | `Optional[str]` no thread **e** em cada `Message` de `messages[]` | Traz `count`, `limit`, `next_page_token` no próprio thread |
| `ThreadItem` | `inboxes.threads.list` | `Optional[str]` | Sem `messages[]` aninhadas |
| `Draft` | `inboxes.drafts.get` | `Optional[str]` | Traz `text`, `html` |
| `DraftItem` | `inboxes.drafts.list` | `Optional[str]` | Sem `text`/`html` |
| `ListMessagesResponse` | `inboxes.messages.list` | — | `count`, `limit`, `next_page_token`, `messages[]` (ordem por `timestamp` desc) |
| `ListThreadsResponse` | `inboxes.threads.list` | — | `count`, `limit`, `next_page_token`, `threads[]` (ordem por `timestamp` desc) |
| `ListDraftsResponse` | `inboxes.drafts.list` | — | `count`, `limit`, `next_page_token`, `drafts[]` (ordem por `updated_at` desc) |

Fatos apurados:

1. **`preview` existe nos seis modelos de leitura.** Isso confirma o requisito
   do plano: `mail_get_draft` devolve `preview` e entra no escopo junto com
   `mail_list_drafts`.
2. **Nenhum modelo do SDK expõe `snippet`.** `snippet` está em `FENCE_FIELDS`,
   mas é um nome morto no SDK 2.0.26 — a proteção real depende de `preview`.
3. **`preview` pode chegar de quatro formas**: chave ausente do payload,
   `null`, `""` ou string. Só a string não vazia é conteúdo a delimitar.
4. **A serialização preserva `null` explícito.** `_serialize` usa
   `model_dump(mode="json", exclude_none=True)`, mas o serializador do SDK é
   `mode="plain", when_used="json"` (`agentmail/core/pydantic_utilities.py`),
   de modo que `exclude_none` só remove campos que o provider não enviou.
   Resultado: `"preview": null` chega ao consumidor quando o provider manda a
   chave com `null`; quando a chave não vem, ela não aparece. Os dois casos
   precisam ser tratados sem erro.
5. **Um envelope vazio serializa como `{"count": 0, "messages": []}`** — os
   campos opcionais não enviados ficam de fora, e essa forma precisa ser
   preservada.

## 3. Caminho de formatação por tool

| Tool | Chamada SDK | Modelo | Formatador | `preview` hoje |
|---|---|---|---|---|
| `mail_read_message` | `inboxes.messages.get` | `Message` | `format_fenced` | presente, **sem delimitadores** |
| `mail_get_thread` | `inboxes.threads.get` | `Thread` (+ `messages[]`) | `format_fenced` | **sem delimitadores** no thread e em cada mensagem aninhada |
| `mail_list_messages` | `inboxes.messages.list` | `ListMessagesResponse` | `format_response` | **sem delimitadores** |
| `mail_list_threads` | `inboxes.threads.list` | `ListThreadsResponse` | `format_response` | **sem delimitadores** |
| `mail_list_drafts` | `inboxes.drafts.list` | `ListDraftsResponse` | `format_response` | **sem delimitadores** |
| `mail_get_draft` | `inboxes.drafts.get` | `Draft` | `format_response` | **sem delimitadores** |

Por que `FENCE_FIELDS` sozinho não corrige o problema:

- `FENCE_FIELDS` (`src/percival_agentmail_mcp/client.py:464`) é
  `text`, `html`, `extracted_text`, `extracted_html`, `subject`, `from`, `to`,
  `cc`, `bcc`, `preamble`, `snippet`. **`preview` não está na lista.**
- `fence_message_payload` (`client.py:558`) cerca apenas as chaves de
  `FENCE_FIELDS`: num objeto individual, em cada item de `messages[]` e no
  próprio nível da thread. `preview` fica de fora em todas as leituras de
  detalhe.
- As três listagens passam por `format_response` (`client.py:649`), que só
  serializa — nenhum fence é aplicado. **Acrescentar `preview` a
  `FENCE_FIELDS` não alcança as listagens**, e `format_fenced` também não
  conhece as coleções `threads[]` e `drafts[]`.
- Nenhuma resposta de escrita carrega `preview`: `reply`, `reply_all` e
  `forward` devolvem `SendMessageResponse`, `messages.update` devolve
  `UpdateMessageResponse` e `threads.update` devolve `UpdateThreadResponse` —
  nenhum dos três tem `preview`. O campo só existe nos caminhos de leitura
  listados acima.

### A armadilha lista → string

`_fence_value` (`client.py:544`) trata uma lista como um bloco só e a
devolve **como string** (`"\n".join(...)`). Se as listagens usassem esse
caminho para `to`, `cc`, `bcc`, `senders` ou `recipients`, o tipo mudaria de
lista para string — quebra de contrato expressamente proibida pelo plano. O
formato de listagem deve cercar **apenas** `preview` (que é string) e nunca
passar uma lista por `_fence_value`.

## 4. A única mudança intencional de resposta

- `preview` **textual e não vazio** passa a sair entre
  `CONTENT_FENCE_START` e `CONTENT_FENCE_END`, exatamente **um par** de
  marcadores por campo, no mesmo formato do corpo do email
  (`"\n{START}\n{valor}\n{END}\n"`).
- **Nome e tipo preservados**: a chave continua `preview` e continua sendo
  string. Não renomear para `snippet`, não normalizar o campo para outro
  nome, não remover o campo.
- **Marcadores internos neutralizados antes de cercar**, com a lógica já
  existente de `neutralize_fence_markers` / `_fence_external_text`: um `preview`
  que já traga `--- EMAIL BODY END ---` não pode criar um segundo limite nem
  fechar a cerca que o cerca.
- **`preview` ausente, `null` ou `""` não mudam**: a chave some, vale `null` ou
  vale `""` como antes, sem erro e sem chave nova.
- **Uma aplicação por campo**: na thread, o `preview` do thread e o de cada
  mensagem aninhada são cercados uma vez cada; não há cercamento duplo.
- **Invariantes do resto do contrato preservados**: chaves, tipos, formato do
  envelope, ordem e número de itens, ids, labels, cursor (`next_page_token`),
  `count` e `limit`. As listas de destinatários continuam listas.
- **Caminho de erro intocado**: `format_error` monta o envelope
  `status`/`message`/`code`/`upstream_details` sem passar por formatação de
  conteúdo — nenhum `preview` aparece nele e nada muda ali.
- **Entrada não mutada**: a formatação trabalha sobre a cópia serializada; o
  objeto recebido do SDK fica intacto.
- **Documentação** (etapa 3): README e CHANGELOG precisam declarar que
  `preview` é texto externo delimitado e que delimitar **não** equivale a
  confiar no conteúdo — o delimitador informa a origem, não autoriza o
  consumidor a executar instruções do email.

## 5. Fora do escopo desta mudança (lacunas registradas)

| Lacuna | Onde | Situação |
|---|---|---|
| `preview` em eventos da inbox | `mail_list_inbox_events` → envelope `events[]` com `ReceivedMessage`, que tem `preview` | Fora do escopo enumerado do plano; abrir item separado |
| `senders` / `recipients` da thread | `mail_get_thread` | Não estão em `FENCE_FIELDS`; não são cercados nem nas leituras de detalhe. Lacuna pré-existente |
| `subject`, `from`, `to`, `cc` das listagens | `mail_list_messages`, `mail_list_threads`, `mail_list_drafts` | Seguem sem cercar; só `preview` entra nesta mudança |
| `preview` nas respostas de busca do SDK | `search_messages_response`, `search_threads_response` | Este servidor não expõe tools de busca |

## 6. Evidência da verificação

Verificação offline com fixtures sintéticas dos modelos do SDK 2.0.26 e os
formatadores reais (`format_fenced` / `format_response`):

| Verificação | Resultado |
|---|---|
| `preview` na leitura de mensagem (`format_fenced`) | sem delimitadores |
| `preview` no thread e nas mensagens aninhadas (`format_fenced`) | sem delimitadores nos dois níveis |
| `preview` nas três listagens (`format_response`) | sem delimitadores |
| `preview` na leitura de rascunho (`format_response`) | sem delimitadores |
| `subject` na leitura de detalhe | cercado (comportamento atual a preservar) |
| `senders` / `recipients` da thread | não cercados (lacuna registrada) |
| `to` na listagem, após serialização | continua `list` |
| `_fence_value` sobre uma lista | devolve `str` — a armadilha da seção 3 |
| `preview` `null` e `preview` `""` | preservados como `null` e `""` |

Nenhuma requisição de rede foi feita; nenhuma credencial foi lida; nenhum dado
de inbox real entrou na verificação.

## 7. Restrições fixadas para a etapa 3

1. Reutilizar a lógica existente de neutralização de marcadores e delimitação
   (`_fence_external_text`), sem um segundo conjunto de marcadores.
2. O formato de listagem percorre **apenas** as coleções conhecidas
   (`messages[]`, `threads[]`, `drafts[]`) e o objeto de detalhe, verificando o
   tipo de cada item antes de formatá-lo.
3. A formatação **não** é ligada a `format_response` globalmente: isso
   afetaria campos de controle e tools não relacionadas.
4. Nenhuma lista de destinatários pode atravessar `_fence_value`.
5. O tratamento dos campos já cercados nas leituras de detalhe não muda.

## 8. Superfície de API fixada pelas regressões da etapa 2

As regressões escritas na etapa 2 fixam a superfície pública que a etapa 3
precisa entregar:

| Elemento | Assinatura | Quem usa |
|---|---|---|
| Detalhe | `format_fenced(obj) -> str` — o conjunto `FENCE_FIELDS` **mais** `preview` | `mail_read_message`, `mail_get_thread` |
| Listagens e rascunho | `format_fenced_preview(obj) -> str` — **apenas** `preview` | `mail_list_messages`, `mail_list_threads`, `mail_list_drafts`, `mail_get_draft` |

A separação é deliberada: `format_fenced` cerca também `subject`, `from`,
`to`, `cc`, `bcc`, `text` e `html` — e `to`/`cc`/`bcc` são listas, que
`_fence_value` transformaria em string. Aplicar `format_fenced` às
listagens e à leitura de rascunho mudaria mais do que `preview` e quebraria
o tipo das listas de destinatários, o que o contrato proíbe. Por isso as
listagens e o rascunho recebem um formatador próprio, que só toca em
`preview`.

O nível de payload (`fence_preview_payload`) é detalhe de implementação: ele
percorrerá o objeto de detalhe e as coleções conhecidas, verificando o tipo
de cada item antes de formatá-lo, e é aplicado **uma vez por campo** — o
`preview` do thread e o de cada mensagem aninhada são cercados uma única
vez cada.
