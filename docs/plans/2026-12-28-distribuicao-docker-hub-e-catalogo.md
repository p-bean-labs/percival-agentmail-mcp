# AgentMail — Qualificar a imagem oficial e integrar ao Percival

**Data** 2026-12-28 · **Estado** etapa 1 fechada; etapa 2 parcial e interrompida · **Primeiro alvo** Linux x86-64

O instalador baixa o AgentMail e o registra como **Aguardando configuração**.
Depois que o cliente fornece credenciais na configuração do Percival, o gestor
valida a caixa e torna as ferramentas disponíveis. O release deste projeto
fornece o mesmo digest ao instalador e ao catálogo curado da PBLabs.
[Plano 18 do Percival](../../../nanobot/docs/plans/18-2026-12-28-percival-runtime-mcps-incluidos.md) ·
[Plano 19 do Percival](../../../nanobot/docs/plans/19-2026-12-28-percival-instalador-mcps-incluidos.md) ·
[Plano 20 do Percival](../../../nanobot/docs/plans/20-2026-12-28-percival-skill-configuracao-mcps.md) ·
[Plano 3 da IaC](../../../positronic-bean-IaC/docs/plans/03-loja-mcp-docker-hub.md) ·
[Estratégia PBLabs](../../../positronic-bean-IaC/docs/PBLabs_MCP_Distribution_Services_Strategy_v2.0.md)

Este plano não é um único push. A imagem só existe como release quando um SHA
limpo, uma versão, um digest publicado e uma prova de pull anônimo apontam
para os mesmos bytes. Metadados sem digest não são instaláveis. Evidência de
uma imagem local, sobretudo `dirty`, não acompanha o digest novo.

## Papéis

- **Operador** é Bill Kopp. Só ele cria repositório e token no Docker Hub,
  environment e secrets no GitHub, aprova a execução protegida e autoriza
  escrita em outro repositório ou mudança de `review.status`. O agente não
  vê o token, não autentica o `gh` e não marca o catálogo como `approved`.
- **Agente** prepara o checkout, o workflow, a evidência local e os registros.
  Push e tag só depois da autorização explícita e dos gates do operador.
- **CI** executa o que o workflow descreve. Um workflow escrito e não
  executado não é gate verde.

Tarefas do operador estão marcadas com **Operador.** no título. O restante
é do agente ou da CI, salvo indicação contrária.

## Ordem e o que cada fase realmente entrega

```text
1  perfil local (fechada; imagem dirty, não é o pin)
2  candidata no checkout + gates locais
   -> operador: versão, testes, repo público, token, environment
3  push de main + CI de mudança verde
4  tag + workflow protegido + digest publicado
5  pull anônimo e registro do artefato
6  ficha de release para o Plano 18          <- entrega de origem
7  metadados do índice, ainda sem promoção
8  promoção da loja                          <- só com prova de catálogo
```

A etapa 6 é a entrega de origem. O gestor e o instalador usam a imagem já
entregue. A promoção da loja não bloqueia essa entrega e não acontece no
mesmo commit da publicação.

## Ponto de partida

No checkout `5a870d4`, o produto declara `0.5.0`. A imagem stdio roda como
`1000:1000` e já lê chave e identidade da caixa de arquivos. A CI constrói
localmente no runner, executa smoke e bloqueia achados altos e críticos
conforme o workflow atual. A entrada do índice está em `0.4.0`, com status
`manifest-approved` e destino Docker Hub proposto.
[Configuração](../../src/percival_agentmail_mcp/config.py) ·
[Dockerfile](../../Dockerfile) ·
[CI](../../.github/workflows/ci.yml) ·
[Entrada do índice](../../../pblabs-mcp-index/servers/agentmail/pblabs.app.yaml)

**Atualização 2026-12-28, observada e não publicada:**

| Item | Estado observado |
| --- | --- |
| Repositório canônico | `p-bean-labs/percival-agentmail-mcp`, público, id `1236125927` |
| URL antiga | `bill-kopp-ai-dev/percival-agentmail-mcp` redireciona para o mesmo id |
| Remote local | `git@github.com-pblabs:p-bean-labs/percival-agentmail-mcp.git` |
| `user.email` do repo | `p.bean.labs@gmail.com` |
| Conta Docker Hub | `pbeanlabs` existe; dono público Bill Kopp / Positronic Bean Labs |
| Repo Docker Hub | `pbeanlabs/percival-agentmail-mcp` responde HTTP 404 |
| Environment `release` | a API pública lista `total_count: 0` |
| `gh` | não autenticado |
| Tags, releases, PyPI | nenhum |
| GHCR | não confirmado; token anônimo devolveu HTTP 403 |
| Checkout | `3a336c6` local, não enviado; `main` 3 commits à frente de `origin/main` (`5a870d4`) |
| Versão | `0.5.1`, confirmada pelo operador em 2026-12-28; ainda não commitada |
| Árvore | corte `0.5.1`, CHANGELOG, tolerância dos testes e este plano ainda não commitados |

## Etapa 1 — Perfil de execução

Fechada em 2026-12-28 no Engine 29.10.1, `linux/amd64`. Não autoriza push e
não é o pin de release.

- [x] **1.1 · Padronizar os arquivos de credenciais.**
  `AGENTMAIL_API_KEY_FILE` e `AGENTMAIL_INBOX_ID_FILE`, destinos
  `/app/.secrets/agentmail_api_key` e `/app/.secrets/agentmail_inbox_id`.
  Leitura pelo UID/GID 1000, mounts individuais somente leitura. O perfil
  gerenciado declara só essas referências. Literais continuam com precedência
  para desenvolvimento. Arquivos ausentes, inválidos, ilegíveis e válidos
  exercitados. Chave, identidade da caixa e corpo do provedor não aparecem
  em erros e logs.
- [x] **1.2 · Fixar rede e readiness.** Bridge com egress ao AgentMail, sem
  bind de dados ou de workspace. Configuração faltante falha antes de falar
  com o cliente. Timeout de startup e respostas para indisponibilidade,
  credencial recusada e caixa inválida qualificados. CI usa o double e
  distingue a verificação do provedor. Caixa dedicada só com
  `mail_get_status` e leitura segura. Nenhum envio compõe o smoke.
  [Lifespan](../../src/percival_agentmail_mcp/server.py) ·
  [Compose](../../docker-compose.yml)
- [x] **1.3 · Qualificar parada e troca de configuração.** Stdio com stdout
  exclusivo do protocolo, um init, EOF, SIGINT e SIGTERM. O código reserva
  até 2 s à chamada em curso e até 5 s ao fechamento do pool. Grace period
  de referência: 10 s no Compose. Rotação e retorno preservaram a revisão
  anterior até a validação.
  [Relatório de readiness](../../../positronic-bean-IaC/docs/reports/2026-10-26-percival-agentmail-mcp-iac-readiness-report.md)

### Evidência da etapa 1

Imagem exercitada: `percival-agentmail-mcp:0.5.0-stage1-dirty`, ID
`sha256:e2f3d8de667642ce6164f3aa7bf2de820212fa0985d1a0f1d979ee17814f4c2c`,
revisão `b59a31c841d274086188d7cb4b3c1687cf03f7f6-dirty`. O relato completo
fica no checkout local, fora da árvore pública.

| Prova | Resultado |
| --- | --- |
| Configuração ausente, stdin aberto | exit 1 em 1,22 s; zero chamadas ao provedor |
| Arquivos válidos, UID 1000, mounts somente leitura | `initialize`, 32 tools, `mail_get_status` online |
| 401 / 404 | exit 1 em 1,37 s; sem chave, caixa ou corpo do provedor nos logs |
| Provedor mudo, timeout 30 s | exit 1 em 92,99 s; 3 tentativas |
| EOF / SIGINT / SIGTERM com stdin aberto | exit 0; SIGTERM em 2,27 s, sem `SIGKILL` |
| Rotação e retorno de imagem | revisão anterior preservada; A e B voltaram a responder |
| Caixa dedicada, sem envio | `mail_get_status` online; leitura segura `active`; startup 1,56 s |

Requisito para o gestor no Plano 18, ainda não exercido pelo broker:

- montar só os dois arquivos, individuais e somente leitura, lidos pelo
  UID/GID 1000; não colocar os valores no ambiente;
- não iniciar o container enquanto a configuração faltar;
- rede bridge com egress ao AgentMail, sem bind de dados ou de workspace;
- grace period de parada de pelo menos 10 s;
- espera de startup maior que `3 × AGENTMAIL_TIMEOUT` mais a folga medida
  (92,99 s com o padrão de 30 s) quando o provedor não responde.

## Etapa 2 — Candidata, publicação e pull público

O item antigo "preparar e publicar" escondia identidade, versão, contrato de
teste, pré-voo, credencial, environment, CI de mudança, tag imutável,
gates do workflow, registro do digest e homologação anônima. Cada um abaixo
é uma subtarefa com dono e aceite próprio.

### 2.0 · Decisões já confirmadas pelo operador

- [x] Identidade canônica do GitHub: `p-bean-labs/percival-agentmail-mcp`.
  Remote pelo alias `git@github.com-pblabs`. Não publicar pelo remote
  `bill-kopp-ai-dev`.
- [x] Destino OCI: `docker.io/pbeanlabs/percival-agentmail-mcp`.
- [x] Primeira plataforma: somente `linux/amd64`.
- [x] Tag Git `vX.Y.Z` vira tag OCI `X.Y.Z`. Sem tag mutável `latest`.
- [x] Publicação pelo workflow protegido, não por `docker push` local.
- [x] Push de `main` e, depois dos gates, da tag, autorizado em 2026-12-28.
  A tag ainda não foi criada porque o repositório público, o token e o
  environment `release` ainda não existem.
- [x] Versão da candidata: **`0.5.1`**. Confirmado pelo operador em
  2026-12-28. `0.5.0` continua nomeando a imagem de `d7eb1f4`
  (`sha256:60b0e87165943259fa47f85d84524c8285b4f67035fd61ee56bc4942dbb2f9ec`),
  pinada no Positronic e descrita em `[0.5.0] — 2026-11-23`. Não republicar
  `0.5.0` e não abrir `0.6.0` neste ciclo.
- [x] Testes de contrato: skip quando `docs/mcp/` ou `docs/plans/` não estão
  no checkout. O alinhamento de `pyproject.toml`, `uv.lock`, README, CHANGELOG
  e CI continua obrigatório. `server.json` e `pblabs.app.yaml` não voltam a
  este repositório. O catálogo valida a cópia do `pblabs-mcp-index`.
- [x] Caixa real: não bloqueia a tag. Depois do digest publicado, e antes da
  ficha ao Plano 18, uma leitura segura sem envio nesse digest. A prova da
  etapa 1 não transfere.
- [x] Token Docker Hub: push só em `pbeanlabs/percival-agentmail-mcp` se a UI
  permitir. Se não permitir, token de conta, gravado só no environment
  `release`, com a limitação escrita neste plano antes do uso. Sem senha da
  conta.
- [x] Proteção de `main`: sem force-push e sem exclusão da branch. Sem exigir
  pull request. Não substitui o environment `release`.
- [x] Escrita seguinte, só depois do digest e sem promoção: a ficha no Plano 18
  e os metadados no `pblabs-mcp-index`, este último permanecendo
  `manifest-approved`. A promoção para `approved` não está autorizada.

### 2.1 · Operador. Decisões de versão e de contrato — fechadas

Fechadas em 2026-12-28. O registro está em 2.0. Não reabrir sem evidência
nova de colisão de bytes ou de falha da suíte no checkout público.

- [x] **Operador. Versão `0.5.1`.** Motivo: `0.5.0` já identifica outros
  bytes. O corte na árvore já usa `0.5.1`.
- [x] **Operador. Skip dos testes de contrato** quando o arquivo operator-only
  não existe. Motivo: `3b04a22` tirou esses arquivos do repositório público
  de propósito; a CI não pode depender deles.

Aceite: cumprido. As escolhas estão escritas neste plano, sem "suposição".

### 2.2 · Fechar o corte no checkout

Dono: agente. A versão `0.5.1` está confirmada. Estado em 2026-12-28:
aplicado na árvore, ainda não commitado.

- [ ] Versão única em `pyproject.toml`, `uv.lock`, README (`**Version X.Y.Z**`)
  e `tests/test_public_contract.py` (`VERSION`).
- [ ] `uv lock` só para a linha do projeto. Não regenerar dependências.
- [ ] CHANGELOG: manter `[0.5.0] — 2026-11-23` intacto. Mover `[Unreleased]`
  para a versão escolhida, com data, e deixar `[Unreleased]` vazio.
- [ ] Registrar no CHANGELOG o que o corte realmente adiciona e que a superfície
  pública continua 32 tools e 3 prompts. Incluir `*_FILE` só com o
  comportamento já implementado: arquivo regular, somente leitura, literal
  tem precedência, falha nomeia a variável e não o caminho nem o conteúdo.
- [ ] Labels OCI `source` e `documentation` e `project.urls` apontam para
  `https://github.com/p-bean-labs/percival-agentmail-mcp`. Já estão em
  `3a336c6` para os labels e as URLs. Não reescrever a atribuição histórica
  do README/`percival.OS` neste ciclo.
- [ ] `server.json` do índice continua com `repository.url` antigo
  (`bill-kopp-ai-dev/percival-agentmail`, sem `-mcp`). A correção é da etapa 4,
  não deste checkout. A escrita nesse repositório já está autorizada para
  depois do digest, sem promoção.
- [ ] Não criar a tag neste passo.

Aceite: `uv run ruff check .`, `uv run ruff format --check .` e
`uv run pytest --cov` verdes no checkout que será enviado. Evidência local
de 2026-12-28, ainda não commitada: ruff limpo; 486 passed, 2 skipped;
cobertura 89,39%.

### 2.3 · Pré-voo local da candidata exata

Dono: agente. Não substitui a CI e não autoriza o push da imagem. Existe
porque o workflow de release nunca rodou e não há `actionlint` nesta estação.

- [ ] Commitar o corte. Anotar o SHA de 40 caracteres. Esse SHA é o único
  `GIT_SHA` válido para a candidata.
- [ ] Construir localmente, sem push, com `VERSION` igual à versão fechada e
  `GIT_SHA` igual a esse SHA. Plataforma `linux/amd64`.
- [ ] Registrar, em campos separados: image ID, plataforma, digests das bases
  do Dockerfile, digest do `uv.lock`, versão, revisão, licença `MIT`, user
  não-root, ausência de `EXPOSE` e de `HEALTHCHECK`.
- [ ] Repetir na imagem carregada, não numa reconstrução posterior:
  `--version`; conformance stdio com double (`initialize`, `tools/list`,
  `mail_get_status` online, as oito tools de Calendar, UID 1000, contrato
  do Compose); falha sanitizada sem configuração; inspeção dos labels
  `version`, `revision`, `licenses` e `source`.
- [ ] Trivy `v0.76.1`, scanners `vuln` e `secret`, tipos `os,library`.
  Registrar a versão do scanner e a data do banco que `trivy --version`
  imprimir. Gate: zero HIGH e zero CRITICAL, `ignore-unfixed=false`.
  Achado alto ou crítico não é transferido de scan antigo: ou se corrige e
  se reconstrói, ou se escolhe outra versão. A disposição do scan de
  `d7eb1f4` (2026-11-23, zero achados) não vale para este SHA.
- [ ] SBOM CycloneDX da mesma image ID. Syft não está instalado no host; o
  gerador da CI é `anchore/sbom-action`. O SBOM local, se houver, é
  evidência auxiliar e não substitui o artefato da release.
- [ ] Conferir que a árvore está limpa antes do push. Um SHA `-dirty` não
  entra na tag.

Aceite: um registro local com SHA, image ID e resultado de cada gate. O
registro não é RepoDigest e não entra no `server.json`.

### 2.4 · Operador. Abrir o destino no Docker Hub

O agente não cria repositório nem token. A credencial local desta estação
está associada ao usuário `pbeanlabs`; isso não autoriza push fora do
workflow e não prova o escopo do token.

- [ ] **Operador. Criar** `pbeanlabs/percival-agentmail-mcp` **como público.**
  Confirmar na UI que a visibilidade ficou pública. Repositório privado faz
  o pull anônimo falhar e não serve ao instalador.
- [ ] **Operador. Não publicar tag manual** nesse repositório. A primeira tag
  `X.Y.Z` nasce do workflow. Tag já publicada com outros bytes obriga versão
  nova; tag publicada não é reescrita.
- [ ] **Operador. Criar um token de acesso.** Decisão de 2026-12-28: push só
  em `pbeanlabs/percival-agentmail-mcp`, se a UI permitir escopo por
  repositório. Se a UI só oferecer escopo de conta, o token ainda pode ser
  usado, desde que fique só no environment `release` e a limitação seja
  escrita neste plano antes do primeiro push. Não usar a senha da conta.
- [ ] **Operador. Não colocar** `AGENTMAIL_API_KEY`, `AGENTMAIL_INBOX_ID` nem
  caminhos de segredo real em secret de CI, em variável de workflow ou em
  log. O smoke de release usa só o double.

Aceite: a URL pública do repositório existe e o token foi criado. O valor
do token não entra neste plano, no git nem no chat.

### 2.5 · Operador. Abrir o environment protegido no GitHub

Observado em 2026-12-28: `GET /repos/p-bean-labs/percival-agentmail-mcp/environments`
devolveu `total_count: 0`. O `gh` não está autenticado, então o agente não
cria environment, não grava secret e não lê proteção de branch (HTTP 401).

- [ ] **Operador. Criar o environment** `release` no repositório canônico.
  O workflow referencia esse nome. Outro nome faz o job falhar antes do push.
- [ ] **Operador. Exigir revisão** nesse environment. O revisor é o próprio
  operador. Sem essa proteção, "workflow protegido" é só um rótulo.
- [ ] **Operador. Gravar somente neste environment** os secrets
  `DOCKERHUB_USERNAME` e `DOCKERHUB_TOKEN`. Não são secrets do repositório
  inteiro: o job `verify` não tem environment e não pode vê-los.
- [ ] **Operador. Confirmar** que o workflow de tag não recebe
  `GITHUB_TOKEN` com permissão de escrever conteúdo. O workflow pede
  `contents: read`, `id-token: write` e `attestations: write` só no job que
  publica.
- [ ] **Operador. Proteger `main`.** Decisão de 2026-12-28: bloquear force-push
  e exclusão da branch. Não exigir pull request: o push direto já autorizado
  continua válido. Não substitui o environment `release` e não bloqueia a tag
  se ainda não tiver sido aplicada.

Aceite: environment `release` visível, com revisão obrigatória e com os dois
secrets presentes. O agente confirma a existência pela API depois que o
operador disser que terminou; não pede o valor dos secrets.

### 2.6 · Enviar `main` e exigir CI de mudança verde

Dono: agente para o push; CI para os jobs; operador só se a proteção de
branch pedir revisão.

- [ ] Push de `main` pelo alias `github.com-pblabs`. Não usar o remote
  `bill-kopp-ai-dev`, mesmo que ele redirecione para o mesmo repositório.
- [ ] Não incluir a tag neste push.
- [ ] Esperar o workflow `CI` no SHA enviado. Jobs exigidos: teste em Python
  3.11 e 3.12, lint, cobertura, build `linux/amd64`, smoke `--version`,
  conformance com double, falha sanitizada, inspeção de user/portas/healthcheck,
  SBOM, Trivy com gate HIGH/CRITICAL e upload de
  `docker-evidence-agentmail-<SHA>`.
- [ ] CI vermelha bloqueia a tag. Corrigir em commit novo. Não marcar o run
  antigo como evidência da correção.
- [ ] Guardar a URL do run e o SHA. Evidência de outro SHA não transfere.

Aceite: `origin/main` igual ao SHA do pré-voo e o run de CI desse SHA verde.

### 2.7 · Criar a tag imutável

Dono: agente, somente depois de 2.4, 2.5 e 2.6. O operador já autorizou a
tag; a condição que faltava eram os gates, não um novo pedido de consentimento
para a mesma tag e o mesmo SHA.

- [ ] Tag anotada `vX.Y.Z` no SHA exato que passou na CI de mudança. O nome
  sem `v` é a tag OCI. Versão no `pyproject.toml` e nome da tag têm de
  coincidir; o workflow recusa divergência.
- [ ] Push só de `refs/tags/vX.Y.Z`. Não mover a tag se o workflow falhar.
  Falha depois da tag implica versão nova, não `git tag -f` e não apagar a
  tag para reutilizar o nome.
- [ ] Não disparar `workflow_dispatch`. O caminho de publicação é a tag.

Aceite: `git ls-remote` mostra a tag no SHA da CI verde, e o workflow
`Release` foi criado para essa tag.

### 2.8 · Workflow de release — o que ele tem de provar

Dono: CI. O arquivo `.github/workflows/release.yml` está em `3a336c6` e não
foi executado. Tratar o texto abaixo como contrato do arquivo, não como
resultado.

O workflow só dispara em tag `v*.*.*`. A forma exata `vX.Y.Z` é recusada no
job se não bater com `pyproject.toml`.

Job `qualify`:

- [ ] Reutiliza `ci.yml` por `workflow_call`. Não duplica a suíte.
- [ ] Falha aqui impede login e impede push.

Job `publish`, environment `release`:

- [ ] **Operador. Aprovar** a revisão do environment quando o GitHub pedir.
  Sem essa aprovação o job não publica. Isso é o controle, não um atraso.
- [ ] Login só com `DOCKERHUB_USERNAME` e `DOCKERHUB_TOKEN`.
- [ ] Um build `linux/amd64`, carregado localmente no runner, com
  `VERSION` e `GIT_SHA` do SHA da tag.
- [ ] Gates nessa imagem, antes do push: `--version`; conformance com double
  e as oito tools de Calendar; falha sanitizada sem configuração; user
  não vazio; sem portas; sem healthcheck; labels de versão, revisão, licença
  e source.
- [ ] Trivy `v0.76.1` via a action já pinada em `ci.yml`: relatório completo,
  gate HIGH/CRITICAL com exit 1, scan de segredo no repositório e na imagem.
  Registrar scanner e data do banco a partir de `trivy --version`.
- [ ] SBOM CycloneDX e manifesto de build da mesma imagem.
- [ ] Push da imagem já qualificada, sem segundo build. Tag OCI `X.Y.Z`.
  Sem `latest`.
- [ ] Capturar o digest `sha256:` impresso pelo push. Para esta imagem de uma
  plataforma, sem attestation no registry, esse digest é também o digest do
  manifesto da plataforma. Se um passo futuro anexar attestation ao registry
  e o digest da tag mudar, o registro tem de usar o digest final, não o
  intermediário.
- [ ] Atestar procedência com `actions/attest` para esse digest, sem
  `push-to-registry`, para não transformar a tag num índice sem querer.
  A evidência fica na API de attestations do GitHub.
- [ ] Gravar `release-record.json` com repositório, tag, digest publicado,
  digest do manifesto da plataforma, image ID, versão, revisão, plataforma,
  licença e URL do run. Subir o artefato
  `release-evidence-agentmail-<SHA>`.

Job `verify`, sem environment e sem login:

- [ ] `docker pull docker.io/pbeanlabs/percival-agentmail-mcp@sha256:<digest>`.
- [ ] HTTP 429 ou `toomanyrequests`: até 4 tentativas, espera 30/60/90 s,
  mesmo pin. Erro de acesso (`unauthorized`, `denied`) falha na hora e é
  classificado como repositório não público ou digest inacessível. Digest ou
  repositório inexistente falha na hora, sem retry.
- [ ] Conferir plataforma `linux/amd64`, labels, user, ausência de portas e
  de healthcheck, `--version` e conformance com double na imagem puxada.
- [ ] O image ID puxado tem de ser o image ID que passou nos gates. Divergência
  falha o job.
- [ ] Gravar `verify-record.json` e subir
  `release-verification-agentmail-<SHA>`.

Aceite: os três jobs verdes no run da tag, com os dois artefatos presentes.
Run vermelho não é release. Não reexecutar o mesmo run esperando que um
cache ou um secret ausente se corrija sozinho sem saber a causa.

### 2.9 · Registrar o artefato publicado

Dono: agente, a partir dos artefatos do run. Não copiar digest de memória
nem de `docker push` local.

- [ ] Transcrever para este plano, em campos separados: repositório, tag,
  digest publicado, digest do manifesto da plataforma, image ID, SHA, versão
  do Trivy, data do banco, URL do run, URL da attestation.
- [ ] Conservar os artefatos do run. Eles são o contrato de release e a base
  de rollback. Não apagar a tag anterior se alguma existir; nesta data não
  existe tag anterior.
- [ ] Não promover o índice neste passo. Digest publicado não é
  `review.status: approved`.

Aceite: a seção de evidência da release neste plano cita só valores que
aparecem nos artefatos do run.

### 2.10 · Homologar o pull em Engine limpo

Dono: agente no Engine local, depois do job `verify`. O job de CI já puxa
sem credencial; esta subtarefa repete a prova no Engine 29.10.1 do operador,
porque o Plano 18 pede a prova no Engine do produto, não só no runner.

- [ ] `docker logout` não é passo deste plano. Não alterar a sessão Docker
  do operador. O pull anônimo se prova com um contexto ou com o job `verify`,
  que não tem credencial.
- [ ] Pull pelo digest e pela plataforma `linux/amd64`. Não pull pela tag
  mutável. A tag `X.Y.Z` só é conferida como alias do mesmo digest.
- [ ] Repetir `--version`, labels, user, ausência de portas e healthcheck,
  `initialize`, `tools/list` e `mail_get_status` contra o double, com os dois
  arquivos sintéticos montados somente leitura em
  `/app/.secrets/agentmail_api_key` e `/app/.secrets/agentmail_inbox_id`.
- [ ] Aplicar o perfil direto no Engine: sem bind de dados, sem bind de
  workspace, rede bridge, UID 1000. Grace period não é reprovado aqui; o
  requisito de 10 s continua para o gestor.
- [ ] Classificar falha de acesso e de digest como em 2.8. HTTP 429 repete
  com backoff limitado no mesmo pin.
- [ ] **Operador. Caixa real, decisão fechada em 2026-12-28.** Não bloqueia a
  tag. A prova da etapa 1 não transfere. Depois do digest publicado, e antes
  da ficha ao Plano 18, fazer uma leitura segura sem envio nesse digest:
  `mail_get_status` e a leitura segura já usada na etapa 1. Sem essa leitura,
  a ficha declara a caixa real como não transferida e não segue para o Plano 18.

Aceite: um registro com o digest puxado, o image ID e o resultado da
conformance. Esse registro é o que a ficha de release pode citar.

## Etapa 3 — Ficha de origem para o Plano 18

Esta etapa entrega o que a fase 1 do Plano 18 consome. Não promove a loja.

### 3.1 · Montar a ficha de release

Dono: agente, no repositório do produto ou neste plano, com os valores de
2.9 e 2.10. ID estável já fixado pelo Plano 18: `pblabs.percival-agentmail`.
`mcp_name` já proposto e coerente com a org: `io.github.p-bean-labs/percival-agentmail-mcp`.

A ficha precisa ter, em campos próprios, não num parágrafo:

- [ ] ID estável, `mcp_name`, publisher `Positronic Bean Labs`, licença `MIT`.
- [ ] Repositório Git canônico e SHA.
- [ ] Referência OCI `docker.io/pbeanlabs/percival-agentmail-mcp@sha256:<digest>`.
  Versão em campo separado. Tag `X.Y.Z` em campo separado. Não usar tag sem
  digest como identificador instalável.
- [ ] Plataforma `linux/amd64`. Não anunciar `linux/arm64`.
- [ ] Transporte `stdio`. User `1000:1000`. Sem porta publicada. Sem healthcheck.
- [ ] Mounts: só os dois arquivos, somente leitura, destinos fixos. Sem volume
  de dados. `writable_data: false`.
- [ ] Rede: bridge, egress ao AgentMail. Sem bind de workspace.
- [ ] Segredos por referência de arquivo. Nenhum valor.
- [ ] Timeouts medidos na etapa 1, marcados como requisito do gestor e não
  como prova do broker: startup maior que `3 × AGENTMAIL_TIMEOUT` mais a
  folga de 92,99 s no padrão de 30 s; grace period de pelo menos 10 s.
- [ ] Superfície exercitada: 32 tools, 3 prompts, `mail_get_status` como prova
  segura. Não listar compatibilidade com Positronic nem com macOS/Windows.
- [ ] Links para SBOM, scan, attestation e para os dois registros de pull.
- [ ] Rollback: digest anterior conservado, ou a declaração explícita de que
  não há release anterior no Docker Hub.

Aceite: a ficha não contém placeholder, image ID local no lugar de digest,
nem a imagem dirty da etapa 1.

### 3.2 · Entregar a ficha à fase 1 do Plano 18

Dono: agente, no checkout do Percival, depois que a ficha existir. Isso é
escrita em outro repositório (`nanobot`).

- [x] **Operador.** autorizou em 2026-12-28 a escrita da ficha no Plano 18,
  somente depois que o digest e a leitura segura nesse digest existirem.
  Não altera o runtime do Percival. Não autoriza o bundle `positronic-apps`.
- [ ] Registrar no Plano 18 o SHA da ficha, o digest e a plataforma, no formato
  que a fase 1.2 desse plano já pede: commit, versão, repositório, tag,
  digest, plataforma, procedência, SBOM, scan e pull anônimo.
- [ ] Não alterar o runtime do Percival neste passo. A refatoração começa
  depois da conferência das quatro fichas.
- [ ] O repositório `positronic-apps` não estava disponível neste checkout em
  2026-12-28. Não inventar o pin do bundle. Registrar a entrega ao bundle
  como bloqueada até o checkout existir e o operador autorizar.

Aceite: o Plano 18 cita esta ficha e o digest, ou a entrega está explícita
como bloqueada.

## Etapa 4 — Metadados do índice, ainda sem promoção

Repositório distinto: `/home/bill/Projects/pblabs-mcp-index`. Em 2026-12-28 o
remote observado era `git@github.com:bill-kopp-ai-dev/pblabs-mcp-index.git`.
Não assumir que esse remote foi transferido. Não editar o índice no meio da
etapa 2.

O validador (`scripts/catalog.py`) exige, para entrada de catálogo: um único
pacote OCI `stdio`; identificador que case `^\S+@sha256:[a-f0-9]{64}$`;
schema `2025-12-11`; `name` igual a `mcp_name`; versão igual nos dois
arquivos; `approved_release` igual à versão; segredos obrigatórios do
manifesto iguais aos `environmentVariables` com `isRequired` e `isSecret`;
nenhum campo `value`. `manifest-approved` não entra no catálogo.

### 4.1 · Reconciliar identidade e versão

- [x] **Operador.** autorizou em 2026-12-28 o commit e o push dos metadados
  deste digest, pelo remote que for o dono real. Confirmar o remote antes de
  escrever. `review.status` permanece `manifest-approved`. Esta autorização
  não promove o catálogo.
- [ ] `server.json` `repository.url` passa a
  `https://github.com/p-bean-labs/percival-agentmail-mcp`. O URL atual,
  `bill-kopp-ai-dev/percival-agentmail`, está errado no dono e no nome.
- [ ] `version` de `server.json` e de `pblabs.app.yaml` passa a ser a versão
  publicada, não `0.4.0` e não a versão de uma imagem que não foi a publicada.
- [ ] `identifier` permanece sem digest até 2.9. Identificador instalável antes
  do digest é proibido pelo Plano 3 da IaC.

### 4.2 · Fechar `server.json` quando o digest existir

- [ ] `identifier`:
  `docker.io/pbeanlabs/percival-agentmail-mcp@sha256:<digest publicado>`.
  Sem tag nesse campo. Versão no campo `version`.
- [ ] Um pacote, `registryType: oci`, transporte `stdio`.
- [ ] Manter `AGENTMAIL_API_KEY` e `AGENTMAIL_INBOX_ID` como segredos não
  obrigatórios, sem `value`. Manter `*_FILE` como `filepath` obrigatório e
  não secreto. As descrições continuam apontando para os dois destinos em
  `/app/.secrets/`.
- [ ] Schema pinado:
  `https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json`.
- [ ] Validar o arquivo contra
  `schemas/server.schema.2025-12-11.json` do índice. Não só contra o olho.

### 4.3 · Fechar `pblabs.app.yaml` sem inventar observação

- [ ] `id: pblabs.percival-agentmail`. `mcp_name` igual ao `name` do
  `server.json`. `publisher: Positronic Bean Labs`. `source_class: official`.
- [ ] `compatibility.products` permanece `[percival]`. Não acrescentar
  `positronic`: o Plano 5 da IaC é que qualifica esse gestor, e o pin local
  de 2026-11-23 não é esta release.
- [ ] `compatibility.platforms: [linux/amd64]`.
- [ ] `configuration.required_secrets` continua nomeando os dois segredos que
  o `server.json` marca como obrigatórios e secretos. `writable_data: false`.
  `security.needs_network: true`.
- [ ] Mounts: os dois alvos, `kind: secret`, `access: read-only`,
  `required: true`, `source: installation-configured`. Sem path de host.
- [ ] `lifecycle.grace_period_seconds`: o requisito entregue ao gestor é 10 s.
  Só gravar `10` se o schema e o contrato tratarem isso como requisito, não
  como observação. Não converter a prova local da etapa 1 em observação de
  broker.
- [ ] `lifecycle.observed` continua `unverified` / `not-observed` até o broker
  do Plano 18 exercer o perfil. A prova de Engine direto não preenche esses
  campos.
- [ ] `review.status` permanece `manifest-approved` nesta etapa. Não escrever
  `approved` nem `approved_release` aqui.

### 4.4 · Ficha `servers/agentmail/README.md`

O Plano 3 da IaC pede essa ficha antes da promoção. Ela não existe hoje no
diretório do AgentMail (só `server.json` e `pblabs.app.yaml`).

- [ ] Descrição e efeito das tools, sem colar schema nem instrução de ataque.
- [ ] Publisher, repositório, licença, imagem, versão, digest, transporte.
- [ ] Rede, volumes, segredos por referência, riscos, instalação, atualização,
  restauração e data da revisão.
- [ ] Só compatibilidade exercitada: Percival ainda não exercido pelo broker;
  dizer isso, não implicar o contrário.

Aceite da etapa 4: arquivos do índice coerentes entre si e com o digest, `review.status` ainda `manifest-approved`, `catalog.yaml` ainda sem esta entrada. `python scripts/catalog.py --check` continua verde. Isso não é promoção.

## Etapa 5 — Promover a loja

Não começa com a publicação da imagem. Começa quando a prova de catálogo do
Plano 3 da IaC e a qualificação do gestor pedida por esse plano existirem.
Docker MCP Catalog e GitHub Pages continuam opcionais.

- [ ] **Operador. Promoção não autorizada.** Decisão de 2026-12-28: publicar a
  imagem e atualizar os metadados não mudam `review.status` para `approved`.
  Esta autorização continua em aberto e só pode ser dada depois da prova de
  catálogo desta etapa.
- [ ] Qualificar aquisição e instalação pelo gestor com snapshot isolado do
  índice, pinado pelo SHA-256 de `public/catalog.json` e dos arquivos
  referenciados. Reusar só provas de runtime do mesmo digest e do mesmo perfil.
- [ ] Só então: `review.status: approved`, `approved_release` igual à versão
  publicada, entrada em `catalog.yaml`.
- [ ] Gerar `public/catalog.json` por `python scripts/catalog.py --write`.
  Não editar o JSON à mão. Rodar o gerador duas vezes e comparar.
- [ ] `python scripts/catalog.py --check` e a suíte do índice verdes.
  Entrada sem digest tem de continuar recusada.
- [ ] CI do índice, se passar a existir neste ciclo, roda `--check` em pull
  request e em `main`. Não é pré-requisito para a ficha de origem.
- [ ] Push do índice pelo remote dono, na mesma autorização do lote. Confirmar
  o remote antes do push.
- [ ] O mesmo digest aparece na ficha, no `server.json`, no catálogo gerado e
  na referência entregue ao Plano 18 e ao Plano 19.

Aceite: uma entrada aprovada cujo identificador é o digest homologado, e um
`catalog.json` reproduzível. `manifest-approved` não aparece como instalável.

## Aceite deste plano

- [ ] **Origem.** A imagem pública no digest registrado passa conformance
  stdio e a leitura segura de caixa na fixture. A receita Docker confirma os
  dois mounts somente leitura, ausência de bind de dados, timeout de startup
  e encerramento normal. Evidência com provedor real, se o operador a pedir
  para este digest, fica em registro separado.
- [ ] **Entrega.** O Plano 18 consegue citar SHA, versão, repositório, tag,
  digest, plataforma e as URLs de SBOM, scan, attestation e pull sem abrir
  este repositório para adivinhar o valor.
- [ ] **Integração no Percival.** Fora deste repositório, mas o perfil entregue
  tem de ser suficiente para o Plano 18 provar: sem configuração, sem
  contêiner ativo; com configuração válida, `mail_get_status`; desativação
  fecha a sessão, retira as tools e preserva as referências de credenciais.
- [ ] **Metadados e loja.** A ficha reconcilia versão do produto e do índice.
  Declarações `*_FILE` e mounts batem com a imagem publicada. O perfil
  continua stateless. O digest homologado é o mesmo no catálogo promovido e
  na composição encaminhada ao instalador. Promoção sem esse digest não fecha
  este item.

## Fora deste plano

- Refatorar o runtime do Percival, o instalador ou a skill de configuração.
- Acrescentar `positronic` em `compatibility.products`.
- Publicar `linux/arm64` ou streamable HTTP.
- Reescrever tags. Claim no MCP Registry oficial (`io.github.p-bean-labs/...`)
  além de usar o nome já proposto.
- Colocar segredo real em CI, em imagem, em log ou neste plano.
- Tratar a imagem dirty da etapa 1, ou a imagem `d7eb1f4`, como a release.

## Riscos que mudam a próxima ação

| Risco | Efeito | Próxima ação |
| --- | --- | --- |
| Versão diferente de `0.5.1` | A decisão de 2026-12-28 deixa de valer | Só reabrir com colisão de bytes nova |
| Environment ou token ausente | Tag dispara run vermelho e o nome da tag fica gasto | Não criar a tag |
| Repositório Docker Hub privado ou inexistente | `verify` falha por acesso ou digest | Operador corrige a visibilidade; não reescrever a tag |
| CI de `main` vermelha | Tag publicaria bytes não qualificados | Corrigir em commit novo |
| Workflow reconstruir e o image ID divergir | O job `verify` falha de propósito | Tratar como release falha; versão nova |
| Scan HIGH/CRITICAL no SHA novo | Disposição antiga não vale | Corrigir o lock ou a base e repetir o pré-voo |
| Promover `manifest-approved` cedo | Cliente trata metadado como instalável | Etapa 5 só depois da prova de catálogo |

## Evidência da etapa 2 — 2026-12-28 (execução parcial)

Execução interrompida por instrução do operador antes do push. Nenhum push,
nenhuma tag, nenhuma imagem publicada e nenhuma escrita em registry ou no
índice.

**Feito e confirmado pelo operador**

- Identidade canônica, remote, `user.email`, labels OCI e `project.urls`.
- Destino `docker.io/pbeanlabs/percival-agentmail-mcp`.
- Sem `latest`. Publicação pelo workflow, não por push local.
- Autorização de push de `main` e da tag, condicionada aos gates. A tag não
  foi criada.
- Em 2026-12-28, as seis decisões que estavam abertas: versão `0.5.1`; skip
  dos testes de contrato quando o arquivo operator-only não existe; leitura
  segura no digest publicado antes da ficha, sem bloquear a tag; token com
  escopo do repositório, ou de conta se a UI não permitir, só no environment
  `release`; `main` sem force-push e sem exclusão, sem exigir PR; ficha no
  Plano 18 e metadados no índice autorizados depois do digest, sem promoção.

**Preparado, não executado**

- `.github/workflows/release.yml` em `3a336c6`, com `qualify`, `publish` e
  `verify` no formato descrito em 2.8. `ci.yml` expõe `workflow_call`.
- O arquivo não rodou. Não há `actionlint` nesta estação. `gh` não autenticado.

**Corte `0.5.1` confirmado, ainda não commitado**

- Versão `0.5.1` aplicada na árvore: `pyproject.toml`, `uv.lock`, README,
  CHANGELOG e `VERSION` do teste de contrato. Decisão do operador, não mais
  suposição.
- Testes de contrato fazem skip quando `docs/mcp` ou o plano de refatoração
  não estão no checkout. Gate local dessa árvore: ruff limpo; 486 passed,
  2 skipped; 89,39% de cobertura.

**Estado do checkout no momento da interrupção**

- Commit local `3a336c6`, não enviado.
- Árvore com o corte `0.5.1`, a tolerância dos testes e a revisão deste plano
  ainda não commitados.
- `main` local 3 commits à frente de `origin/main` (`5a870d4`): `b59a31c`,
  `a11227f`, `3a336c6`.
- Nenhuma tag.

**Próxima ação**

Operador executa o que a decisão já fixou e o agente não pode fazer: criar o
repositório público, o token no escopo decidido, o environment `release` com
os dois secrets e a proteção de `main` sem force-push. Agente então commita o
corte `0.5.1`, faz o pré-voo, envia `main`, espera a CI e só depois cria a tag.
