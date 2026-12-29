# AgentMail — Qualificar a imagem oficial e integrar ao Percival

**Data** 2026-12-28 · **Estado** perfil local e corte `0.5.1` concluídos, publicação pendente · **Primeiro alvo** `linux/amd64`

A entrega de origem é uma imagem oficial homologada no Docker Hub e uma
ficha com o pin e o perfil de execução para a fase 1 do Percival 18. O gestor
registra o AgentMail como **Aguardando configuração** e só inicia o servidor
e oferece suas ferramentas após validar a configuração. O Plano 19 consome
o pin validado pelo Plano 18 na composição atestada do instalador. O Plano
20 usa o estado do gestor e recebe as credenciais pela configuração autenticada.
A entrada instalável na loja tem aceite próprio.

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

A publicação histórica do core usou a sessão Docker Hub do host. Para o
AgentMail vale a rota aprovada neste projeto e prevista pela IaC 03, com
publicação em GitHub Actions por tag e environment protegido. A convenção
deste MCP é Git `vX.Y.Z` e OCI `X.Y.Z`, em conformidade com a IaC 03.

## Estado verificado e decisões vigentes

- [x] Perfil de execução qualificado localmente e incluído em `a11227f`.
- [x] Identidade canônica do GitHub e workflow de release commitados em
  `3a336c6`. Destinos `p-bean-labs/percival-agentmail-mcp` no GitHub (ID
  `1236125927`) e `docker.io/pbeanlabs/percival-agentmail-mcp` no Docker Hub.
  O remote local usa `github.com-pblabs`.
- [x] Corte `0.5.1` em `0a7be51`, com versão alinhada em `pyproject.toml`,
  `uv.lock`, cabeçalho do README, CHANGELOG e teste de contrato. Os checks
  que dependem de arquivos internos ausentes são pulados no checkout público.
  Resultado local registrado no corte: ruff limpo, 486 testes passaram,
  2 pulados, cobertura de 89,39%. A versão `0.5.0` já identifica a imagem
  local usada pelo Positronic, de `d7eb1f4`
  (image ID `sha256:60b0e87165943259fa47f85d84524c8285b4f67035fd61ee56bc4942dbb2f9ec`).
- [x] Na revisão do checkout, `main` e a referência local `origin/main`
  coincidiam em `fb26d97`, incluindo os commits acima. Nenhuma tag Git
  local. Essa observação não confirma CI remota ou estado do registry.
- [ ] Confirmar o estado externo. Na última verificação registrada,
  o repositório Docker Hub devolvia HTTP 404, a API do GitHub listava
  zero environments e o `gh` estava sem autenticação. O plano anterior
  não registrou run de release, publicação ou digest. Confirmar esses
  pontos antes de criar a tag.
- [ ] Reconciliar o índice. O checkout do índice ainda registra `0.4.0`,
  `manifest-approved`, URL de origem antiga e identificador OCI sem digest.

Bill Kopp é o único operador e revisor. A decisão de 2026-12-28 já cobre
push de `main` e da tag após os gates para `0.5.1`, publicação pelo workflow,
uma leitura segura com caixa de teste após o push OCI e, depois da homologação,
a ficha no Plano 18 e o commit/push dos metadados no índice mantendo
`manifest-approved`. A promoção é uma operação distinta e permanece sem
autorização. O operador configura o destino, suas credenciais e a proteção
do GitHub. A revisão no environment aplica a decisão ao run da tag.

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
  por `initialize` para três tentativas de `AGENTMAIL_TIMEOUT`, acrescidas
  de backoff e folga operacional. Com timeout padrão de 30 s, os 92,99 s
  medidos são o total observado. Reavaliar o orçamento no digest e no
  Engine qualificados.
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

## Etapa 2 — Candidata e publicação protegida

### 2.1 · Fechar o SHA da candidata

- [ ] Fixar o SHA completo de um checkout limpo em `main`. Conferir a versão
  de `pyproject.toml` contra lock, CHANGELOG e saída do CLI. Corrigir antes
  da tag os exemplos de build do README e o `VERSION` de desenvolvimento
  do Compose, que ainda apontam para `0.5.0`. Manter o histórico do CHANGELOG.
- [ ] Revisar os workflows nesse SHA. O `publish` atual chama `docker push`
  sem um controle de colisão. Antes da primeira tag, garantir que uma
  versão OCI já publicada não será sobrescrita. Preferir imutabilidade das
  tags SemVer no Docker Hub, se disponível. Sem ela, exigir verificação
  inequívoca de ausência antes do push e serialização das publicações desse
  repositório pelo workflow. Falha de consulta não é prova de ausência.
  [Tags imutáveis no Docker Hub](https://docs.docker.com/docker-hub/repos/manage/hub-images/immutable-tags/)
- [ ] Conferir a validação do workflow para a primeira execução. Hoje
  `publish` valida versão, revisão e user não vazio, e `verify` confere
  origem e licença após o push. Conferir origem, licença e UID/GID efetivos
  também antes do push. Tornar explícitos o `DOCKER_CONFIG` limpo e a
  plataforma do pull em `verify`. Resolver a tag no registry e reconciliar
  o digest com o push. A igualdade entre o digest publicado e o da
  plataforma só vale após confirmar que o registry serviu um manifesto
  simples. Se servir um índice, registrar ambos os digests.
- [ ] Executar o pré-voo local afetado no SHA escolhido. Registrar lint,
  formato, testes e, se houver build local, associar a conformance e o scan
  ao seu image ID. Aproveitar a CI de mudança para o build e os gates
  completos. A imagem de referência para SBOM e scan da release será a que
  o job `publish` testar e enviar.
- [ ] Com o SHA final no remoto canônico, registrar o run de `CI` verde
  nesse SHA, com Python 3.11 e 3.12, lint, cobertura, build `linux/amd64`,
  smoke, conformance com double, SBOM, Trivy e
  `docker-evidence-agentmail-<SHA>`. Consultar o run existente antes de
  disparar outro. Corrigir falhas em novo commit antes de criar a tag.

### 2.2 · Operador · Configurar registry e GitHub

Pode avançar em paralelo à seleção e à CI de `main`. A tag depende dos
gates de 2.1 e 2.2.

- [ ] Confirmar por UI que `pbeanlabs/percival-agentmail-mcp` existe e é
  público. Confirmar a proteção contra republicação definida em 2.1.
- [ ] Criar token com push limitado ao repositório se disponível. Se a UI
  só oferecer token de conta, registrar a limitação antes de usá-lo.
  Guardar `DOCKERHUB_USERNAME` e `DOCKERHUB_TOKEN` só no environment
  `release`. A rota usa token e o smoke de CI recebe credenciais sintéticas.
- [ ] Criar `release` com Bill como revisor obrigatório. Conferir na UI a
  regra e os nomes dos secrets, sem acessar os valores. Manter
  `Prevent self-review` desativado quando o push da tag usa a identidade
  do próprio revisor. A existência do environment na API não prova que
  a revisão está ativa. [Configuração de environments no GitHub](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)
- [ ] Configurar a proteção acordada de `main` contra exclusão e force-push,
  com push direto permitido. A revisão de `release` é o gate da publicação.

### 2.3 · Publicar a imagem qualificada

- [ ] Confirmar que a tag Git e a tag OCI ainda estão livres. Criar a tag
  anotada `v0.5.1` no SHA exato da CI verde, enviar apenas essa ref e
  registrar o SHA apontado pela tag remota e a URL do run `Release`.
- [ ] `qualify` reutiliza a CI de mudança. Em `publish`, o operador revisa
  o run da tag no environment `release`. A credencial Docker fica restrita
  a esse job, que usa `contents: read`, `id-token: write` e
  `attestations: write`.
- [ ] `publish` constrói uma imagem `linux/amd64` com `VERSION` e `GIT_SHA`
  da tag. Na imagem carregada, executa `--version`, conformance stdio com
  double (incluindo as oito tools de Calendar), falha sanitizada sem
  configuração e inspeção do contrato do container. Gera manifesto do
  build, SBOM CycloneDX e relatórios Trivy da imagem exata. Registrar versão
  do scanner (fixada em `v0.76.1` no workflow atual), data do banco, scan do
  repositório e da imagem para segredos e gate de zero HIGH/CRITICAL
  (`os,library`, `ignore-unfixed: false`).
- [ ] Enviar a própria imagem testada, sem reconstrução. Publicar só a tag
  de versão `0.5.1`. Registrar o digest servido pelo registry e atestar
  esse digest no GitHub. Preservar `release-record.json` e os arquivos em
  `release-evidence-agentmail-<SHA>`.
- [ ] `verify` roda sem credenciais Docker Hub e com Engine limpo. Puxa por
  digest para `linux/amd64`, confere plataforma, labels, `--version` e
  conformance com double, e compara o image ID com o da imagem escaneada.
  Preservar `verify-record.json` em `release-verification-agentmail-<SHA>`.
  Para HTTP 429, até quatro tentativas com 30/60/90 s no mesmo pin. Em
  erro de acesso ou manifesto ausente, parar e diagnosticar.
- [ ] Registrar o estado após cada falha. Se o push já ocorreu, classificar
  a imagem como **publicada, homologação pendente**. Recuperar o digest
  e a evidência existentes e repetir só a verificação ou atestação afetada,
  sem repetir `publish`. Se os bytes ou o SHA precisarem mudar após a tag,
  abrir nova versão. Conservar as tags Git e OCI já publicadas.

## Etapa 3 — Homologar a origem e entregar a ficha

- [ ] Homologar o perfil direto da etapa 1 no Linux descartável 29.10.1
  usado pelo Percival. Usar o mesmo digest do job `verify`. Se o job
  já comprovar a combinação de Engine e perfil exigida, citar seu registro.
  Caso contrário, adquirir a imagem na fixture com Engine sem cache,
  `DOCKER_CONFIG` vazio, `--platform linux/amd64` e `repo:tag@sha256:…`.
  Verificar a procedência pública e registrar Engine e image ID. Executar
  o perfil independentemente do gestor e do Compose de desenvolvimento.
- [ ] Pelo perfil direto e no mesmo digest, validar `initialize`, `tools/list`
  e a chamada segura em fixture, configuração ausente, o orçamento de
  startup com provedor sem resposta e parada normal. Registrar controles
  aplicados e tempos observados. Fazer estes ensaios na mesma sessão,
  reaproveitando resultados do mesmo artefato e perfil.
- [ ] **Operador.** Com a caixa dedicada, repetir `mail_get_status` e uma
  leitura segura, sem envio, contra o provedor real nesse digest. Registrar
  só o resultado sanitizado. Esta prova é posterior à publicação e
  obrigatória para a ficha, conforme a decisão registrada.
- [ ] Registrar a ficha canônica neste repositório com os campos abaixo.
  Citar run e artefatos e preservar a evidência sanitizada e sua identidade
  para consulta após a expiração dos uploads de CI.
- [ ] Entregar a referência à ficha na fase 1 do Plano 18. A conferência
  dos quatro MCPs combina ficha, perfil e metadados da etapa 4. O Plano 18
  repassa o pin ao Plano 19 e verifica a matriz do broker e o lifecycle
  gerenciado. Usar a evidência de origem como insumo para essa qualificação.

### Campos da ficha a preencher na homologação

| Campo | Conteúdo exigido |
| --- | --- |
| Identidade | `pblabs.percival-agentmail`, `io.github.p-bean-labs/percival-agentmail-mcp` (nome proposto), Positronic Bean Labs, MIT |
| Origem | Repositório canônico, SHA completo, versão do produto, tag Git, run da CI e run da tag |
| Artefato | Repositório OCI, tag, digest de registry, digest do manifesto da plataforma, image ID e `linux/amd64`. Referência `repo:tag@sha256:…` para aquisição e `repo@sha256:…` para o catálogo |
| Evidência | Manifesto de build com bases e lock, attestation e verificação, SBOM, scan e banco, pull anônimo, conformance e leitura real, cada qual ligado ao artefato que cobriu |
| Perfil | Receita homologada, transporte e superfície de 32 tools e 3 prompts, UID/GID, mounts e referências `*_FILE`, rede, restrições, orçamento de startup, grace period, estado inicial e prova de parada |
| Retorno | Digest anterior utilizável ou registro de que é a primeira release no Docker Hub. A reversão do bundle pertence ao Plano 19 |

## Etapa 4 — Reconciliar os metadados do índice

- [ ] Após homologar o digest, confirmar o remote do índice antes da escrita
  autorizada. O checkout observado aponta para
  `git@github.com:bill-kopp-ai-dev/pblabs-mcp-index.git`.
- [ ] Corrigir `server.json` para a URL canônica
  `https://github.com/p-bean-labs/percival-agentmail-mcp`. Alinhar nome e
  versão com `pblabs.app.yaml` e a ficha. Declarar um único pacote OCI stdio
  com identificador `docker.io/pbeanlabs/percival-agentmail-mcp@sha256:…`,
  preenchido com o digest homologado, pelo schema pinado `2025-12-11`.
- [ ] Preservar os nomes base em `required_secrets`. No `server.json`,
  declarar literais da chave e da caixa como secretos opcionais e
  `*_FILE` como `filepath` obrigatório e não secreto, sem campo `value`.
  Manter os dois mounts `secret`, `read-only`, obrigatórios e
  `installation-configured`, sem caminhos do host. Manter
  `writable_data: false`, `needs_network: true`, perfil `linux/amd64` e
  `compatibility.products: [percival]` como candidato.
- [ ] Registrar o requisito de 10 s no perfil da ficha e vincular a receita.
  Preencher `lifecycle.observed` quando houver evidência correspondente
  do gestor. Manter o draft em `manifest-approved`, sem `approved_release`
  e fora de `catalog.yaml`.
- [ ] Incluir a ficha curta em `servers/agentmail/README.md` com operação,
  efeitos das tools, rede, volumes, segredos por referência, riscos,
  instalação, atualização, retorno e data de revisão. Referenciar a ficha
  canônica para identidade e evidências.
- [ ] Validar `server.json` diretamente contra o schema pinado e conferir
  nome, versão, digest e contrato de arquivos entre as duas fontes.
  `python scripts/catalog.py --check` valida o manifesto de draft e o
  catálogo existente. As verificações cruzadas de `server.json` no gerador
  são feitas sobre entradas de `catalog.yaml`.

[Manifesto AgentMail](../../../pblabs-mcp-index/servers/agentmail/pblabs.app.yaml) ·
[server.json](../../../pblabs-mcp-index/servers/agentmail/server.json) ·
[Gerador do índice](../../../pblabs-mcp-index/scripts/catalog.py)

## Etapa 5 — Qualificar e promover a entrada da loja

Esta etapa segue a ordem da IaC 03, que prioriza Notes no piloto. A origem do
AgentMail e sua inclusão no bundle seguem as etapas 3 e 4 e os Planos 18 e 19.

- [ ] Corrigir no índice a divergência de validação dos segredos antes de
  gerar o snapshot de ensaio. O gerador hoje compara `required_secrets`
  apenas aos literais com `isRequired` e `isSecret` verdadeiros. O gestor
  do Percival também aceita o par de literal secreto opcional e
  `*_FILE` obrigatório, não secreto e `filepath`, com mount secreto obrigatório
  somente leitura no destino correspondente. Alinhar o gerador a esse
  contrato, preservando o caso de segredo literal obrigatório dos demais
  apps. Verificar a aceitação do perfil AgentMail e a rejeição de mount
  ausente ou gravável, par incompleto e segredo com `value`. A correção no
  índice pertence ao trabalho de catálogo e requer a autorização aplicável.
  [Consumidor do catálogo no Percival](../../../nanobot/nanobot/mcp_docker/catalog.py)
- [ ] Em cópia isolada do índice, declarar a entrada candidata com
  `approved` e `approved_release` igual à versão e gerar o catálogo para
  ensaio. Fixar o SHA-256 do catálogo e validar os hashes dos arquivos
  referenciados. Usar configuração schema 2, política independente de
  aquisição no broker e consentimento local. Qualificar aquisição por
  digest, entrega dos arquivos e lifecycle com o gestor. Reusar as
  provas aplicáveis do mesmo digest e perfil do Plano 18 e executar os
  passos específicos do catálogo e do Plano 4 da IaC.
  [IaC 04 — Fluxo do gestor](../../../positronic-bean-IaC/docs/plans/04-percival-mcp-agentico.md)
- [ ] Após a qualificação e a autorização de promoção, incluir a entrada
  no catálogo compartilhado com `review.status: approved` e
  `approved_release` igual à versão homologada. Gerar com
  `python scripts/catalog.py --write` duas vezes e conferir determinismo.
  Executar `--check` e a suíte do índice, incluindo recusa de entrada
  sem digest. Registrar o commit e hash do catálogo promovido e publicar
  pelo remote confirmado. A geração de `public/apps/<id>/app.json` e a CI
  do índice são tarefas comuns da IaC 03.

## Aceite

- [ ] **Origem entregue.** Ficha sem campos pendentes, com o digest público
  ligado ao SHA, à plataforma, aos gates e à leitura segura com caixa de
  teste. Plano 18 referencia essa ficha e os drafts do índice refletem o
  mesmo artefato e perfil.
- [ ] **Integração registrada nos planos do Percival.** Plano 18 qualifica
  registro sem credenciais, ativação, desativação e retorno. Plano 19
  incorpora o pin à composição atestada e comprova instalação e recuperação
  na matriz aplicável. Plano 20 entrega a configuração autenticada e a
  projeção de estado do gestor.
- [ ] **Loja promovida separadamente.** Snapshot e política validados pelo
  gestor, autorização de promoção registrada e entrada reproduzível com o
  mesmo digest da ficha. Compatibilidade com Positronic pertence ao Plano
  05 da IaC. Docker MCP Catalog, GitHub Pages, claim no MCP Registry
  oficial e imagens `linux/arm64` ficam fora deste ciclo.
