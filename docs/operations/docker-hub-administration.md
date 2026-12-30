# Manual de operação — administração do Docker Hub dos MCPs oficiais

- **Revisado em:** 2026-12-30 UTC. As respostas do registry e da API do Hub
  registradas aqui foram observadas nessa data contra a conta `pbeanlabs`.
- **Escopo:** criar e configurar no Docker Hub os repositórios da conta
  `pbeanlabs` usados pela publicação dos servidores MCP oficiais (AgentMail,
  Khan Calendar, Deep Research, Notes): visibilidade pública, proteção de
  tags imutáveis e leitura anônima exigida pelo job `verify` do fluxo
  compartilhado. Não cobre o repositório `pbeanlabs/percival`, cujo fluxo de
  publicação é do Percival.
- **Autoridade:** mutação no Docker Hub exige o operador. As operações aqui
  são reversíveis por `PATCH`, exceto a criação de repositório. Nenhuma
  imagem é publicada por este manual.
- **Planos:** [distribuição Docker Hub e catálogo](../plans/2026-12-28-distribuicao-docker-hub-e-catalogo.md).
  O fluxo de publicação é
  [`publish-mcp-dockerhub.yml`](../../.github/workflows/publish-mcp-dockerhub.yml),
  compartilhado por todos os MCPs.

## 1. Princípios

1. **O segredo não entra no repositório nem no `argv`.** O PAT vive no
   credential helper do Docker; toda chamada o lê por pipe. Nunca gravar o
   PAT nem o JWT em arquivo, log ou anotação.
2. **Leitura é barato, escrita exige JWT.** O PAT autentica a API do Hub em
   `Basic` para leitura. A escrita exige o JWT emitido por
   `POST /v2/users/login`. Tratar `401` como ausência de permissão sem
   verificar o método de autenticação é o erro que este manual existe para
   evitar.
3. **A proteção vive no registry, não no workflow.** A regra de tags
   imutáveis é por repositório e é desligada por padrão. O guard do fluxo
   compartilhado é a segunda camada; nenhuma das duas dispensa a outra.
4. **Nenhuma sonda de escrita em repositório de release.** Um `push` de
   teste deixa bytes e tags publicados. A verificação de imutabilidade se faz
   por leitura e pelo endpoint `verify`, não por push.
5. **O registry é a autoridade sobre o que o consumidor vê.** O que decide
   se o job `verify` consegue puxar é a resposta anônima do registry, não o
   campo administrativo da API do Hub.

## 2. Credencial do host

O host guarda a credencial do Docker Hub no credential helper configurado em
`~/.docker/config.json` (`credsStore`). A leitura não imprime nada por
padrão:

```bash
helper=$(python3 -c "import json,os;print(json.load(open(os.path.expanduser('~/.docker/config.json')))['credsStore'])")
creds=$(printf 'https://index.docker.io/v1/\n' | docker-credential-"$helper" get)
user=$(printf '%s' "$creds" | python3 -c 'import json,sys;print(json.load(sys.stdin)["Username"])')
token=$(printf '%s' "$creds" | python3 -c 'import json,sys;print(json.load(sys.stdin)["Secret"])')
unset creds
```

## 3. Obter o JWT para escrita

O `POST /v2/users/login` troca o PAT (como senha) por um JWT. O segredo
percorre o pipe e não aparece na linha de comando:

```bash
jwt=$(printf 'https://index.docker.io/v1/\n' | docker-credential-"$helper" get \
  | python3 -c 'import json,sys; c=json.load(sys.stdin); print(json.dumps({"username":c["Username"],"password":c["Secret"]}))' \
  | curl -fsS -H 'Content-Type: application/json' --data-binary @- \
      https://hub.docker.com/v2/users/login \
  | python3 -c 'import json,sys;print(json.load(sys.stdin)["token"])')
```

Leitura direta, sem JWT:

```bash
curl -fsS -u "$user:$token" \
  https://hub.docker.com/v2/repositories/pbeanlabs/<repositorio>/
```

### A armadilha do `bearer`

Usar o PAT como `Authorization: Bearer <PAT>` faz a API responder:

```text
401 {"message": "A personal access token or organization access token cannot be
used as a bearer. A proper bearer token must be obtained via /v2/auth/token."}
```

Essa mensagem é sobre o **modo de autenticação**, não sobre o escopo do
token. Lê-la como "o token não administra o Hub" leva a pedir uma ação
manual que a credencial já permite. O mesmo PAT que falha como `bearer`
funciona em `Basic` e como senha do `/v2/users/login`. Antes de concluir que
falta permissão, repetir a leitura com `Basic` e comparar.

## 4. Endpoints usados

| Operação | Requisição | Autenticação |
| --- | --- | --- |
| Ler repositório | `GET /v2/repositories/{ns}/{repo}/` | `Basic` com o PAT |
| Listar o namespace | `GET /v2/namespaces/{ns}/repositories?page_size=100` | JWT |
| Criar repositório | `POST /v2/namespaces/{ns}/repositories` | JWT |
| Verificar a regra | `POST /v2/namespaces/{ns}/repositories/{repo}/immutabletags/verify` | JWT |
| Alterar a proteção | `PATCH /v2/namespaces/{ns}/repositories/{repo}/immutabletags` | JWT |

O corpo do `PATCH` aceita `immutable_tags` (booleano) e `immutable_tags_rules`
(lista de expressões). O `POST` de verificação recebe `{"regex": "..."}` e
devolve as tags que a regra alcança — é a leitura que mostra quais tags
publicadas ficam protegidas.

## 5. Semântica do registry (observada em 2026-12-30)

| Requisição anônima a `/v2/{ns}/{repo}/manifests/{tag}` | Significado |
| --- | --- |
| `200` | a tag existe e é publicada |
| `404` `MANIFEST_UNKNOWN` | o repositório é público e a tag não existe |
| `401` `UNAUTHORIZED` | o repositório não existe ou não é público |
| `404` `NAME_UNKNOWN` | o repositório não existe |

Duas regras decorrem disso e valem para qualquer verificação:

- **A listagem de tags não serve para provar nada.** `GET /v2/{ns}/{repo}/tags/list`
  responde `404 NAME_UNKNOWN` tanto para um repositório que não existe
  quanto para um repositório **vazio** que existe e é público. Um destino
  recém-criado, sem nenhum push, é indistinguível de um destino ausente por
  esse endpoint.
- **O token anônimo só recebe escopo de repositório público.** É essa
  diferença de escopo, e não a resposta do `tags/list`, que separa "privado"
  de "inexistente" frente a um leitor sem credencial.

O guard do fluxo compartilhado (`Guard the destination registry`) usa o
endpoint de manifest justamente por isso, e prova a ausência com as
credenciais e sem elas.

## 6. Política de imutabilidade do namespace

Todo repositório de MCP oficial deve ter `immutable_tags_settings` com
`enabled: true` e a regra `.*`, para que nenhuma tag de versão possa ser
reescrita por um novo push. A regra é avaliada sobre as tags existentes: com
`.*`, a tag já publicada também passa a ser imutável.

Estado verificado em 2026-12-30:

| Repositório | Público | Tags imutáveis | Observação |
| --- | --- | --- | --- |
| `pbeanlabs/percival-agentmail-mcp` | sim | `.*`, habilitadas | proteção habilitada neste dia; cobre a tag `0.5.1` |
| `pbeanlabs/percival-khan-calendar` | sim | `.*`, habilitadas | referência do padrão |
| `pbeanlabs/percival-notes-mcp` | sim | `.*`, habilitadas | — |
| `pbeanlabs/percival-deep-research` | sim | `.*`, habilitadas | criado vazio; sem imagem publicada |
| `pbeanlabs/percival` | sim | desligadas | fora do escopo: publicação do Percival |

## 7. Procedimentos

### Habilitar a proteção de um repositório existente

```bash
curl -fsS -X PATCH -H "Authorization: Bearer $jwt" -H 'Content-Type: application/json' \
  --data-binary '{"immutable_tags": true, "immutable_tags_rules": [".*"]}' \
  "https://hub.docker.com/v2/namespaces/pbeanlabs/repositories/<repositorio>/immutabletags"
```

Conferir o resultado e as tags alcançadas pela regra:

```bash
curl -fsS -H "Authorization: Bearer $jwt" \
  "https://hub.docker.com/v2/repositories/pbeanlabs/<repositorio>/" \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["immutable_tags_settings"])'

curl -fsS -X POST -H "Authorization: Bearer $jwt" -H 'Content-Type: application/json' \
  --data-binary '{"regex": ".*"}' \
  "https://hub.docker.com/v2/namespaces/pbeanlabs/repositories/<repositorio>/immutabletags/verify"
```

### Reverter a proteção

O mesmo `PATCH` com `immutable_tags: false` devolve o repositório ao estado
anterior. É a única operação deste manual que reduz proteção; ela exige
decisão explícita do operador e deve ser registrada.

### Criar um repositório novo

```bash
curl -fsS -X POST -H "Authorization: Bearer $jwt" -H 'Content-Type: application/json' \
  --data-binary '{"namespace":"pbeanlabs","name":"<repositorio>","is_private":false,"immutable_tags":true,"immutable_tags_rules":[".*"]}' \
  "https://hub.docker.com/v2/namespaces/pbeanlabs/repositories"
```

O corpo aceita a proteção no mesmo ato da criação. Repositório criado sem
`is_private: false` nasce privado e não serve ao job `verify`, que puxa sem
credenciais.

## 8. O que não fazer

- Não usar `docker push` para "criar" o repositório: o primeiro push cria o
  repositório **privado** e deixa bytes publicados.
- Não enviar imagem de sonda a um repositório de release para testar a
  imutabilidade; a verificação correta é a leitura e o endpoint `verify`.
- Não criar repositório de teste no namespace: a remoção depende de
  `repo_delete` e a conta não deve acumular lixo público.
- Não registrar o PAT, o JWT nem o conteúdo do `docker-credential ... get`
  em arquivo, log de CI ou mensagem.

## 9. Evidência

- Habilitação em `pbeanlabs/percival-agentmail-mcp` em 2026-12-30: `PATCH`
  com resposta `200` e `immutable_tags_settings={"enabled": true,
  "rules": [".*"]}`; `verify` da regra `.*` devolveu `["0.5.1"]`, a tag
  publicada daquele repositório.
- Habilitação em `pbeanlabs/percival-deep-research` em 2026-12-30: mesmo
  `PATCH`, repositório então vazio e público.
- Semântica do registry observada no mesmo dia contra `pbeanlabs/percival`,
  `pbeanlabs/percival-khan-calendar`, `pbeanlabs/percival-agentmail-mcp` e um
  nome inexistente.
