# AgentMail — Qualificar a imagem oficial e integrar ao Percival

**Data** 2026-12-28 · **Revisão** 2026-12-29 · **Estado** `0.5.1` publicada e homologada; índice reconciliado em draft · **Primeiro alvo** `linux/amd64`

A entrega de origem é uma imagem oficial homologada no Docker Hub e uma
ficha com o pin e o perfil de execução para a fase 1 do Percival 18. O gestor
registra o AgentMail como **Aguardando configuração** e só inicia o servidor
e oferece suas ferramentas após validar a configuração. O Plano 19 consome
o pin validado pelo Plano 18 na composição atestada do instalador. O Plano
20 usa o estado do gestor e recebe as credenciais pela configuração autenticada.
A qualificação e a promoção na loja estão fora do escopo deste plano e
seguem os planos próprios da IaC.

[Percival 18 — Runtime](../../../nanobot/docs/plans/18-2026-12-28-percival-runtime-mcps-incluidos.md) ·
[Percival 19 — Instalador](../../../nanobot/docs/plans/19-2026-12-28-percival-instalador-mcps-incluidos.md) ·
[Percival 20 — Configuração](../../../nanobot/docs/plans/20-2026-12-28-percival-skill-configuracao-mcps.md) ·
[IaC 03 — Loja](../../../positronic-bean-IaC/docs/plans/03-loja-mcp-docker-hub.md) ·
[Contrato dos apps MCP](../../../positronic-bean-IaC/docs/mcp-app-contract.md)

## Alinhamento com o Percival

| Referência | Aplicação ao AgentMail |
| --- | --- |
| [Percival 10](../../../nanobot/docs/plans/closed/10-2026-12-11-percival-user-machine-install.md), [Percival 12](../../../nanobot/docs/plans/closed/12-2026-12-14-percival-compose-bind-preflight.md) e [Percival 13](../../../nanobot/docs/plans/closed/13-2026-12-15-percival-installed-tui.md) | Reusar o fluxo já aplicado ao core. Selecionar a origem exata, preservar a imagem validada para o push, obter o digest servido pelo registry e provar o artefato publicado em ambiente limpo. Identificar separadamente a versão da distribuição e a versão da imagem. |
| [Ficha do Percival v0.2.5](../../../positronic-bean-IaC/docs/plans/02-percival-instalacao-maquina-usuario.md#ficha--tag-v025--2026-12-26) e [tarefa recorrente](../../../nanobot/docs/plans/recurring-tasks/ATUALIZAR_INSTALADOR_PERCIVAL.md) | A `v0.2.5` reutilizou o digest da `v0.2.4` e a evidência de scan desse artefato. Reusar provas somente quando a identidade e as condições verificadas continuarem aplicáveis. Usar referência `tag@sha256:…` na ficha e no percurso de aquisição, mantendo o image ID em campo próprio e `repo@sha256:…` no índice. |
| [Candidata do Percival 14](../../../positronic-bean-IaC/docs/plans/02-percival-instalacao-maquina-usuario.md#candidata-do-plano-14--2026-12-27) e [Percival 15](../../../nanobot/docs/plans/15-2026-12-27-percival-diagnostico-broker-mcp-docker.md#extensão-futura-da-distribuição) | A candidata do Plano 14 tem evidência local e ainda aguarda publicação. O broker aceita servidor 27.x no perfil suportado, enquanto o instalador público exige Engine 28 ou posterior. Usar a fixture Linux descartável 29.10.1 para a prova direta do app e deixar a qualificação da combinação gateway/broker para o Plano 18. |
| Percival 18, 19 e 20 | A ficha e os metadados coerentes alimentam a conferência dos quatro MCPs. O Plano 18 qualifica o gestor e publica a imagem candidata do broker no seu próprio fluxo. O Plano 19 instala o conjunto fixado pelo bundle, independentemente da loja. A matriz de hosts e o fluxo de configuração ficam nos planos do Percival. |

O core Percival publica pela sessão Docker Hub do host. Para os MCPs
oficiais, Bill escolheu GitHub Actions por tag, um workflow reutilizável
e o mesmo token cadastrado como secret em cada repositório. O
AgentMail valida esse fluxo primeiro. Notes continua como piloto da loja
no percurso da IaC 03 e 04. A convenção é tag Git `vX.Y.Z` e tag OCI `X.Y.Z`.

## Estado verificado e decisões vigentes

- [x] Perfil de execução qualificado localmente e incluído em `a11227f`.
- [x] Identidade canônica do GitHub registrada em `3a336c6`. Destinos
  `p-bean-labs/percival-agentmail-mcp` no GitHub (ID
  `1236125927`) e `docker.io/pbeanlabs/percival-agentmail-mcp` no Docker Hub.
  O remote local usa `github.com-pblabs`.
- [x] Corte `0.5.1` em `0a7be51`, com versão alinhada em `pyproject.toml`,
  `uv.lock`, cabeçalho do README, CHANGELOG e teste de contrato. Os checks
  que dependem de arquivos internos ausentes são pulados no checkout público.
  Resultado local registrado no corte: ruff limpo, 486 testes passaram,
  2 pulados, cobertura de 89,39%. A versão `0.5.0` já identifica a imagem
  local usada pelo Positronic, de `d7eb1f4`
  (image ID `sha256:60b0e87165943259fa47f85d84524c8285b4f67035fd61ee56bc4942dbb2f9ec`).
- [x] Workflow reutilizável e caller do AgentMail preparados localmente.
  A validação local da mudança passou com 485 testes e 3 pulados em
  cópia limpa. A CI do SHA final e a execução remota da release passaram,
  conforme o registro abaixo.
- [x] A interface confirmou os dois secrets no repositório AgentMail e no
  environment `release`, sem revisores obrigatórios. A publicação
  comprovou os valores cadastrados no repositório.
- [x] Publicar e homologar `0.5.1` pelas etapas 2 e 3. Ver o registro da
  candidata e a [ficha de origem](ficha-agentmail-0.5.1.md).
- [x] Reconciliar o índice pela etapa 4. O commit `0cd5273` registra `0.5.1`,
  origem canônica e OCI por digest, mantendo `manifest-approved` e fora do
  catálogo. A suíte passou com 11 testes e `catalog.py --check` passou.

Bill Kopp é o único operador. A decisão de 2026-12-28 cobre o push de `main`
para obter a CI do SHA candidato e, após os pré-requisitos das etapas 2.1 e
2.2, o push da tag `v0.5.1` e a publicação automática. Também cobre a prova
com caixa real após o push OCI e, após a homologação, a ficha no
Plano 18 e o commit e push dos metadados no índice em `manifest-approved`.
Em 2026-12-29, Bill autorizou a caixa existente do Positronic em lugar da
caixa dedicada inicialmente prevista. A promoção na loja não será executada
neste ciclo. Na decisão de
2026-12-29, Bill dispensou revisores obrigatórios, proteção de `main` contra
exclusão e force-push e environments individuais para os MCPs.

[CI](../../.github/workflows/ci.yml) · [Release](../../.github/workflows/release.yml) ·
[CHANGELOG](../../CHANGELOG.md) ·
[Entrada do índice](../../../pblabs-mcp-index/servers/agentmail/pblabs.app.yaml)

## Etapa 1 — Perfil de execução e evidência local

Perfil candidato para a ficha e para a validação no Plano 18:

- Transporte `stdio`, stdin aberto, sem TTY, stdout reservado ao JSON-RPC
  e diagnóstico sanitizado em stderr. Um init, UID/GID `1000:1000`, sem
  portas publicadas e sem healthcheck HTTP. O lifecycle fica com o gestor.
- Montar os dois arquivos individuais somente leitura. `AGENTMAIL_API_KEY_FILE`
  aponta para `/app/.secrets/agentmail_api_key`; `AGENTMAIL_INBOX_ID_FILE` para
  `/app/.secrets/agentmail_inbox_id`. As variáveis literais têm precedência
  no app para desenvolvimento. O perfil gerenciado fornece só referências.
- Bridge com egress ao AgentMail para readiness, sem binds de dados ou de
  workspace. A receita de referência usa raiz somente leitura, tmpfs em
  `/tmp` de 64 MiB (`noexec,nosuid,nodev`), remove capabilities e aplica
  `no-new-privileges`. O Plano 18 verifica os controles efetivos do broker.
- Sem configuração, o app falha antes de contatar o provedor. No gestor,
  o registro fica pendente sem iniciar o contêiner. Dimensionar a espera
  por `initialize` para três tentativas com o timeout HTTP
  `AGENTMAIL_TIMEOUT`, acrescidas de backoff e folga operacional. Com o
  padrão de 30 s, a prova direta de `0.5.1` observou 92,53 s com o
  provedor sem resposta. O Plano 18 verifica o orçamento pelo gestor.
- Grace period de pelo menos 10 s pela receita. Em parada, o app reserva
  até 2 s para a chamada em curso e até 5 s para fechar o pool. A revisão
  anterior de uma configuração fica disponível até validar a substituta.

[Dockerfile](../../Dockerfile) · [Compose](../../docker-compose.yml) ·
[Lifespan](../../src/percival_agentmail_mcp/server.py) ·
[Retry](../../src/percival_agentmail_mcp/client.py)

### Evidência histórica da etapa 1

Ensaio de 2026-12-28 em Engine 29.10.1, `linux/amd64`, com imagem
`percival-agentmail-mcp:0.5.0-stage1-dirty`, revisão
`b59a31c841d274086188d7cb4b3c1687cf03f7f6-dirty`, image ID
`sha256:e2f3d8de667642ce6164f3aa7bf2de820212fa0985d1a0f1d979ee17814f4c2c`.
O relato completo ficou fora da árvore pública. A prova registra o perfil
direto daquela imagem e orienta a homologação do digest novo.

| Caso | Resultado registrado |
| --- | --- |
| Configuração ausente, stdin aberto | Exit 1 em 1,22 s, zero chamadas ao provedor |
| Arquivos válidos e mounts somente leitura | `initialize`, 32 tools, `mail_get_status` online |
| Respostas 401 e 404 | Exit 1 em 1,37 s, sem chave, caixa ou corpo do provedor nos logs |
| Provedor sem resposta, timeout de 30 s | Exit 1 em 92,99 s, três tentativas |
| EOF, SIGINT e SIGTERM | Exit 0, SIGTERM em 2,27 s, sem `SIGKILL` |
| Rotação e retorno | Revisão anterior preservada, configurações A e B responderam |
| Caixa dedicada | `mail_get_status` online, leitura segura `active`, startup em 1,56 s, sem envio |

## Etapa 2 — Candidata e publicação por tag

### 2.1 · Fechar o SHA da candidata

- [x] Fixar o SHA completo de um checkout limpo em `main`. Conferir a versão
  de `pyproject.toml` contra lock, CHANGELOG, saída do CLI, exemplos do README
  e `VERSION` de desenvolvimento do Compose. Manter o histórico do CHANGELOG.
- [x] Conferir no SHA escolhido o gatilho por tag, o bloqueio de execução
  simultânea por imagem no repositório e a passagem explícita dos dois
  secrets ao workflow reutilizável. No Docker Hub, a proteção já confirmada
  deve cobrir `0.5.1`.
  [Tags imutáveis no Docker Hub](https://docs.docker.com/docker-hub/repos/manage/hub-images/immutable-tags/)
- [x] Executar o pré-voo local afetado no SHA escolhido. Registrar lint,
  formato, testes e, se houver build local, associar a conformance e o scan
  ao seu image ID. Aproveitar a CI de mudança para o build e os gates
  completos. A imagem de referência para SBOM e scan da release será a que
  o job `publish` testar e enviar.
- [x] Com o SHA final no remoto canônico, registrar o run de `CI` verde
  nesse SHA, com Python 3.11 e 3.12, lint, cobertura, build `linux/amd64`,
  smoke, conformance com double, SBOM, Trivy e
  `docker-evidence-agentmail-<SHA>`. Consultar o run existente antes de
  disparar outro. Corrigir falhas em novo commit antes de criar a tag.

### 2.2 · Operador · Configurar registry e GitHub

O cadastro dos secrets pode avançar em paralelo à CI de `main`. A criação
da tag depende da CI verde e do cadastro. A remoção da cópia antiga é
posterior ao primeiro push pelo fluxo novo.

- [x] Bill confirmou pela UI que `pbeanlabs/percival-agentmail-mcp` existe
  e é público. **A proteção contra republicação estava desligada**: em
  2026-12-30 a API do Hub reportou `immutable_tags_settings={"enabled":
  false, "rules": [".*"]}` para esse repositório, com a regra cadastrada e o
  interruptor desligado. A proteção foi habilitada no mesmo dia por
  `PATCH /v2/namespaces/pbeanlabs/repositories/percival-agentmail-mcp/immutabletags`
  com `{"immutable_tags": true, "immutable_tags_rules": [".*"]}`; a resposta
  confirmou `{"enabled": true, "rules": [".*"]}` e o endpoint `verify` da
  regra `.*` devolveu `["0.5.1"]`, a tag publicada daquele repositório, que
  passa a ser imutável. O procedimento está registrado em
  [administração do Docker Hub](../operations/docker-hub-administration.md).
- [x] Bill decidiu compartilhar com os MCPs o token pessoal do Percival e
  adotar rotação. A UI mostrou permissões Read, Write e Delete nos
  repositórios acessíveis pela conta `pbeanlabs` e expiração em 2027-03-12.
- [x] Bill cadastrou `DOCKERHUB_USERNAME` (`pbeanlabs`) e
  `DOCKERHUB_TOKEN` nos secrets do repositório AgentMail. A interface
  confirmou os nomes em **Settings → Secrets and variables → Actions →
  Repository secrets**. A conta GitHub `p-bean-labs` é pessoal. O fluxo
  novo dispensa o environment `release`. O login e o push da release
  confirmaram os valores cadastrados no repositório e a permissão efetiva.
  [Secrets de repositório](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets#creating-secrets-for-a-repository)
- [ ] Após o primeiro push bem-sucedido pelo fluxo compartilhado, remover
  a cópia dos dois secrets cadastrados no environment `release` do AgentMail.
- [x] Bill dispensou a configuração de proteção de `main` contra exclusão
  e force-push para este uso. Os gates automatizados precedem a publicação.

### Padrão para os MCPs oficiais

O [workflow reutilizável](../../.github/workflows/publish-mcp-dockerhub.yml)
fica no repositório público do AgentMail. O AgentMail usa a cópia do mesmo
commit da tag. Depois de validar publicação e pull anônimo no piloto, os
outros cinco MCPs oficiais da IaC 03 passam a chamar
`p-bean-labs/percival-agentmail-mcp/.github/workflows/publish-mcp-dockerhub.yml@<SHA-validado>`.
Cada repositório mantém a própria CI e o gatilho `vX.Y.Z`, passa o nome
da imagem e encaminha somente os dois secrets declarados. O caller concede
`contents: read`, `id-token: write` e `attestations: write` ao job que chama
o workflow. Cadastrar os dois secrets em cada repositório quando ele adotar
o fluxo, usando o mesmo token Docker Hub.

O contrato por MCP é um `Dockerfile` com labels OCI alinhadas ao repositório
canônico, `pyproject.toml`, `uv.lock`, `scripts/write_docker_ci_manifest.py`
e `scripts/docker-release-smoke.sh IMAGE VERSION` com testes e dados
sintéticos próprios do servidor. Usar repositórios públicos no Docker Hub.
O workflow atual depende da imutabilidade das tags de versão para impedir
sobrescrita. Se algum destino não tiver esse recurso, implementar antes de
habilitar sua publicação uma checagem inequívoca da ausência da tag no
registry, junto com a serialização. Na adoção do Weather, substituir o
gatilho de publicação oficial no GHCR e preservar os artefatos anteriores.

Para rotacionar, gerar o sucessor antes do vencimento, atualizar o secret
`DOCKERHUB_TOKEN` em cada repositório que usa o fluxo e a sessão `pbeanlabs`
no host do Percival. Validar o uso do sucessor nos dois percursos antes de
revogar o token anterior. Quando a rotação ocorrer fora de uma release,
verificar login e autorização de push sem enviar imagem. Login bem-sucedido confirma a
autenticação. O push da próxima release comprova a publicação pelo fluxo.

### 2.3 · Publicar a imagem qualificada

- [x] Confirmar que a tag Git e a tag OCI ainda estão livres. Criar a tag
  anotada `v0.5.1` no SHA exato da CI verde, enviar apenas essa ref e
  registrar o SHA apontado pela tag remota e a URL do run `Release`.
  Falha de consulta no remoto ou no registry exige diagnóstico antes da tag.
- [x] `qualify` reutiliza a CI de mudança. O caller passa os secrets do
  repositório ao workflow reutilizável, que faz login no job `publish`
  após os testes e scans da imagem. O job `verify` puxa anonimamente.
- [x] `publish` constrói uma imagem `linux/amd64` com `VERSION` e `GIT_SHA`
  da tag. Na imagem carregada, executa `--version`, conformance stdio com
  double (incluindo as oito tools de Calendar), falha sanitizada sem
  configuração e inspeção da origem, licença, UID/GID efetivos e contrato
  do contêiner. Gera o manifesto de build, o SBOM CycloneDX e os relatórios
  Trivy da imagem exata. Registrar a versão
  do scanner (fixada em `v0.76.1` no workflow atual), data do banco quando
  disponível, scan do
  repositório e da imagem para segredos e gate de zero HIGH/CRITICAL
  (`os,library`, `ignore-unfixed: false`).
- [x] Enviar a própria imagem testada, sem reconstrução, como `0.5.1`.
  Reconciliar o digest retornado pelo push com o digest da tag no registry.
  Se o registry servir um índice, registrar também o digest do manifesto
  `linux/amd64`. Atestar no GitHub o digest retornado para a tag. Preservar
  `release-record.json`, `registry-manifest.json` e os demais arquivos em
  `release-evidence-<SHA>`.
- [x] `verify` usa Engine limpo e `DOCKER_CONFIG` vazio. Puxa por digest
  para `linux/amd64`, compara a plataforma e o image ID com a imagem
  escaneada e repete o smoke do servidor sobre os bytes já inspecionados.
  Preservar `verify-record.json` em `release-verification-<SHA>`.
  Para HTTP 429, até quatro tentativas com 30/60/90 s no mesmo pin. Em
  erro de acesso ou manifesto ausente, parar e diagnosticar.
#### Recuperação em caso de falha

Registrar o estado após cada falha. Após um push bem-sucedido com a
homologação incompleta, classificar a imagem como **publicada, homologação
pendente** e recuperar o digest e a evidência existentes. Em caso de
falha na atestação ou no pull, recuperar a etapa afetada separadamente
com o digest existente e sem novo push. O workflow atual reúne push e
atestação em `publish` e executa `verify` após o sucesso desse job.
Se os bytes ou o SHA precisarem mudar após a tag, abrir nova versão.
Conservar as tags Git e OCI já publicadas.

### Registro da candidata `0.5.1` — 2026-12-29

A tag anotada `v0.5.1` aponta para
`b95c8959c2e638c1d36b7dab0c2a47056a99f6b1` (objeto de tag
`5919f8af3096870545dc2e8b35c0c763b355af7d`). Antes do envio, a tag Git
estava ausente e a consulta à tag OCI retornou 404. A versão foi conferida
no projeto, lock, README, Compose, CHANGELOG e CLI. No checkout limpo,
ruff e formato passaram; 486 testes passaram, dois foram pulados, com
cobertura de 89,39% em Python 3.12.

A [CI de main](https://github.com/p-bean-labs/percival-agentmail-mcp/actions/runs/52519528374)
passou nos testes Python 3.11 e 3.12 e no build, smoke, conformance, SBOM
e gate de vulnerabilidades. A [release](https://github.com/p-bean-labs/percival-agentmail-mcp/actions/runs/52519923944)
passou na qualificação, no build e gates da candidata, no login e push e
no pull anônimo com smoke. O push da imagem examinada e a atestação foram
bem-sucedidos; `gh attestation verify` retornou código 0 para o digest e
repositório canônicos. A publicação comprova os secrets do repositório.

- Referência: `docker.io/pbeanlabs/percival-agentmail-mcp:0.5.1@sha256:addc49e7fd7b7e00937f7cccd49af2fa4d98aaa868337b8b1409b93b3d65c934`.
- Digest do registry e manifesto `linux/amd64`:
  `sha256:addc49e7fd7b7e00937f7cccd49af2fa4d98aaa868337b8b1409b93b3d65c934`.
- Image ID da configuração na CI:
  `sha256:9440ac35b2c8e9852009d7380bc678942c263cb9365da6558fd0a4dda1ef07a4`;
  o pull anônimo da CI conferiu o mesmo ID, na primeira tentativa. No
  Engine descartável com containerd image store, `.Id` é o digest do
  manifesto, `sha256:addc49e7fd7b7e00937f7cccd49af2fa4d98aaa868337b8b1409b93b3d65c934`.
- Trivy `0.76.1`, relatório gerado em `2026-12-29T12:26:31Z`, gate
  HIGH/CRITICAL passou com `ignore-unfixed: false`; scans de segredos do
  repositório e da imagem passaram. O log e `trivy-version.txt` não
  registraram a data do banco original. Um scan complementar do mesmo digest
  com Trivy 0.77.0 e banco atualizado em 2026-12-29 07:14:17 UTC passou
  sem HIGH/CRITICAL; o registro original permanece sem essa data.
- Os arquivos sanitizados, incluindo SBOM, relatórios, manifesto e registros
  da release e verificação, estão em
  [evidências 0.5.1](evidencias/agentmail-0.5.1/SHA256SUMS), com hashes.
  Os uploads originais são `release-evidence-<SHA>` e
  `release-verification-<SHA>` no run de release.

A prova direta foi iniciada em Engine descartável Linux 29.10.1, com
`DOCKER_CONFIG` vazio e aquisição anônima pelo pin. O perfil com init,
UID 1000, raiz somente leitura, tmpfs de 64 MiB, capabilities removidas e
`no-new-privileges`, com arquivos sintéticos montados somente leitura,
passou em `initialize`, `tools/list` (32 tools), `mail_get_status` e
`mail_get_inbox_info` contra double; o processo terminou normalmente por
EOF. Sem configuração, saiu 1 em 1,22 s, sem stdout e com erro sanitizado.
Com double sem resposta, saiu 1 em 92,53 s, com erro sanitizado e sem
stdout. Com a configuração sintética operacional, SIGTERM encerrou o
contêiner em 2,23 s, exit 0, dentro do grace period de 10 s.
Bill autorizou usar a configuração AgentMail existente do Positronic para a
prova real, em lugar de uma caixa comprovadamente dedicada. No mesmo perfil e
digest, `initialize`, 32 tools, `mail_get_status` online e
`mail_get_inbox_info` passaram; saída por EOF com código 0, sem envio e sem
registrar dados ou valores de credenciais. A caixa existente não foi
comprovada como dedicada a testes.

## Etapa 3 — Homologar a origem e entregar a ficha

- [x] Homologar o perfil direto da etapa 1 no Linux descartável 29.10.1
  usado pelo Percival. Usar o mesmo digest do job `verify`. Se o job
  já comprovar a combinação de Engine e perfil exigida, citar seu registro.
  Caso contrário, adquirir a imagem na fixture com Engine sem cache,
  `DOCKER_CONFIG` vazio, `--platform linux/amd64` e `repo:tag@sha256:…`.
  Verificar a procedência pública e registrar Engine e image ID. Executar
  o perfil independentemente do gestor e do Compose de desenvolvimento.
- [x] Pelo perfil direto e no mesmo digest, validar `initialize`, `tools/list`
  e a chamada segura em fixture, configuração ausente, o orçamento de
  startup com provedor sem resposta e parada normal. Registrar controles
  aplicados e tempos observados. Fazer estes ensaios na mesma sessão,
  reaproveitando resultados do mesmo artefato e perfil.
- [x] **Operador.** Bill autorizou a caixa existente do Positronic. Foram
  repetidos `mail_get_status` e leitura segura, sem envio, contra o provedor
  real nesse digest; somente o resultado sanitizado foi registrado.
- [x] Registrar a ficha canônica neste repositório com os campos abaixo.
  Citar run e artefatos e preservar a evidência sanitizada e sua identidade
  para consulta após a expiração dos uploads de CI.
- [x] Entregar a referência à ficha na fase 1 do Plano 18. Para fechar a
  conferência dessa fase, combinar ficha, perfil e metadados da etapa 4.
  O Plano 18 repassa o pin ao Plano 19 e verifica a matriz do broker e o
  lifecycle gerenciado. Reusar a evidência de origem nessa qualificação.

### Campos da ficha de homologação

| Campo | Conteúdo exigido |
| --- | --- |
| Identidade | `pblabs.percival-agentmail`, `io.github.p-bean-labs/percival-agentmail-mcp`, Positronic Bean Labs, MIT |
| Origem | Repositório canônico, SHA completo, versão do produto, tag Git, run da CI e run da tag |
| Artefato | Repositório OCI, tag, digest de registry, digest do manifesto da plataforma, image ID e `linux/amd64`. Referência `repo:tag@sha256:…` para aquisição e `repo@sha256:…` para o catálogo |
| Evidência | Manifesto de build com bases e lock, attestation e verificação, SBOM, scan e banco, pull anônimo, conformance e leitura real, cada qual ligado ao artefato que cobriu |
| Perfil | Receita homologada, transporte e superfície de 32 tools e 3 prompts, UID/GID, mounts e referências `*_FILE`, rede, restrições, orçamento de startup, grace period, estado inicial e prova de parada |
| Retorno | Digest anterior utilizável ou registro de que é a primeira release no Docker Hub. A reversão do bundle pertence ao Plano 19 |

## Etapa 4 — Reconciliar os metadados do índice

- [x] Após homologar o digest, confirmar o remote do índice antes da escrita
  autorizada. O checkout observado aponta para
  `git@github.com:bill-kopp-ai-dev/pblabs-mcp-index.git`; no push, o GitHub
  informou o redirecionamento para `p-bean-labs/pblabs-mcp-index`.
- [x] Corrigir `server.json` para a URL canônica
  `https://github.com/p-bean-labs/percival-agentmail-mcp`. Alinhar nome e
  versão com `pblabs.app.yaml` e a ficha. Declarar um único pacote OCI stdio
  com identificador `docker.io/pbeanlabs/percival-agentmail-mcp@sha256:…`,
  preenchido com o digest homologado, pelo schema pinado `2025-12-11`.
- [x] Preservar os nomes base em `required_secrets`. No `server.json`,
  declarar literais da chave e da caixa como secretos opcionais e
  `*_FILE` como `filepath` obrigatório e não secreto, sem campo `value`.
  Manter os dois mounts `secret`, `read-only`, obrigatórios e
  `installation-configured`, sem caminhos do host. Manter
  `writable_data: false`, `needs_network: true`, perfil `linux/amd64` e
  `compatibility.products: [percival]` como candidato.
- [x] Vincular a ficha e sua receita homologada com o prazo de parada de
  pelo menos 10 s. Manter `manifest-approved`, sem `approved_release`
  e fora de `catalog.yaml`.
- [ ] Atualizar `lifecycle.observed` após a prova pelo gestor no Plano 18.
  Na reconciliação do draft, os campos continuam sem verificação pelo gestor.
- [x] Incluir a ficha curta em `servers/agentmail/README.md` com operação,
  efeitos das tools, rede, volumes, segredos por referência, riscos,
  instalação, atualização, retorno e data de revisão. Referenciar a ficha
  canônica para identidade e evidências.
- [x] Validar `server.json` diretamente contra o schema pinado e conferir
  nome, versão, digest e contrato de arquivos entre as duas fontes.
  `python scripts/catalog.py --check` valida o manifesto de draft e o
  catálogo existente. As verificações cruzadas de `server.json` no gerador
  são feitas sobre entradas de `catalog.yaml`.

[Manifesto AgentMail](../../../pblabs-mcp-index/servers/agentmail/pblabs.app.yaml) ·
[server.json](../../../pblabs-mcp-index/servers/agentmail/server.json) ·
[Gerador do índice](../../../pblabs-mcp-index/scripts/catalog.py)

O índice foi publicado no commit `0cd5273`, após validação direta do
schema, conferência cruzada dos metadados, `catalog.py --check` e 11 testes.
Um teste que exigia ausência de digest foi atualizado para exigir o pin.
O Plano 18 referencia a ficha no commit local `7686215e`; as provas do
gestor permanecem pendentes.

## Conferência local da integração — 2026-12-29

Para a fase 1 do Plano 18, a versão `0.5.1`, o SHA da tag, o pin OCI,
a plataforma, os dois pares de variáveis de segredo, os destinos somente
leitura e o prazo de parada de 10 s foram conferidos entre a ficha, os
registros da release, o Compose e o índice em `0cd5273`. No índice, os
11 testes passaram e `catalog.py --check` validou o catálogo com zero
entradas.

No Percival em `7686215e`, passaram 213 testes de `tests/mcp_docker` e
dos módulos WebUI `test_mcp_presets_api.py` e `test_mcp_presets_runtime.py`,
com Python 3.12 em ambiente temporário e dependências do lock. A suíte
emitiu nove avisos de serialização do Pydantic em fixtures. A cobertura
inclui resolução de referências de segredo por arquivo, política de
mounts, lifecycle do broker e rotas autenticadas do gestor.

- **Plano 18.** A prova com o digest oficial pelo gestor exige o
  provisionamento do bundle e as transições da fase 3. O broker desse
  checkout já solicita init, remoção de capabilities e
  `no-new-privileges`. O caminho de criação ainda precisa aplicar e
  conferir a raiz somente leitura, o tmpfs de 64 MiB em `/tmp` e o prazo
  de parada de 10 s da receita homologada. O acesso ao daemon Docker
  foi negado nesta sessão. Para preencher `lifecycle.observed`, falta
  observar no Engine qualificado o registro sem startup, a ativação com
  os arquivos, as chamadas seguras, a parada, a desativação e o retorno
  à configuração anterior pelo gestor.
- **Plano 19.** Falta uma composição atestada do instalador com o pin
  conferido e a prova de instalação e recuperação nas plataformas
  previstas, usando o conjunto broker/gateway qualificado no Plano 18.
- **Plano 20.** Falta validar pela WebUI a entrega autenticada dos dois
  arquivos privados e a projeção do estado do AgentMail incluído, usando
  as transições do Plano 18.
- **Limpeza operacional.** A exclusão das cópias dos secrets no
  environment `release` continua pendente de autorização específica
  para a exclusão no GitHub.

## Loja — Fora do escopo deste ciclo

A qualificação e a promoção da entrada seguem os planos
[IaC 03](../../../positronic-bean-IaC/docs/plans/03-loja-mcp-docker-hub.md)
e [IaC 04](../../../positronic-bean-IaC/docs/plans/04-percival-mcp-agentico.md),
em trabalho futuro. A instalação dos MCPs incluídos no Percival usa o bundle
fixado do Plano 19 e não depende da promoção no catálogo. A prova do gestor
permanece no Plano 18 e pode ser reaproveitada quando aplicável.

Para o trabalho futuro da loja, permanece registrada a divergência no gerador
do índice. O gerador compara `required_secrets` aos nomes marcados como
obrigatórios e secretos no `server.json`. Na entrada do AgentMail, os
literais são secretos opcionais e as referências `*_FILE` são obrigatórias,
com mounts secretos somente leitura. A validação cruzada da entrada
promovida precisa aceitar esse contrato.

## Aceite

- [x] **Origem entregue.** Ficha com o digest público
  ligado ao SHA, à plataforma, aos gates e à leitura segura com a caixa
  existente autorizada por Bill. Plano 18 referencia essa ficha e os
  drafts do índice refletem o mesmo artefato e perfil.
- [ ] **Integração concluída nos planos do Percival.** Plano 18 qualifica
  registro sem credenciais, ativação, desativação e retorno. Plano 19
  incorpora o pin à composição atestada e comprova instalação e recuperação
  na matriz aplicável. Plano 20 entrega a configuração autenticada e a
  projeção de estado do gestor.

Compatibilidade com Positronic pertence ao Plano 05 da IaC. Promoção na
loja, Docker MCP Catalog, GitHub Pages, claim no MCP Registry oficial e
imagens `linux/arm64` ficam fora deste ciclo.
