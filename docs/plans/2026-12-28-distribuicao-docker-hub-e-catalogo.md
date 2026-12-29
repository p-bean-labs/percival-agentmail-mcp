# AgentMail — Qualificar a imagem oficial e integrar ao Percival

**Data** 2026-12-28 · **Estado** planejado · **Primeiro alvo** Linux x86-64

O instalador baixa o AgentMail e o registra como **Aguardando configuração**.
Depois que o cliente fornece credenciais na configuração do Percival, o gestor
valida a caixa e torna as ferramentas disponíveis. O release deste projeto
fornece o mesmo digest ao instalador e ao catálogo curado da PBLabs.
[Plano 18 do Percival](../../../nanobot/docs/plans/18-2026-12-28-percival-runtime-mcps-incluidos.md) ·
[Plano 20 do Percival](../../../nanobot/docs/plans/20-2026-12-28-percival-skill-configuracao-mcps.md) ·
[Estratégia PBLabs](../../../positronic-bean-IaC/docs/PBLabs_MCP_Distribution_Services_Strategy_v2.0.md)

## Ordem de entrega

Concluir o perfil, publicar a imagem autorizada, homologar o pull por digest em
uma receita Docker independente e entregar a ficha e os metadados candidatos
à fase 1 do Plano 18. A etapa 3.2 é a entrega de origem. A integração pelo
gestor e pelo instalador usa a imagem já entregue. A qualificação e promoção da
loja, na etapa 3.3, ocorrem quando a prova de catálogo estiver disponível.

## Ponto de partida

No checkout `5a870d4`, o produto declara `0.5.0`. A imagem stdio roda como
`1000:1000` e já lê chave e identidade da caixa de arquivos. A CI constrói
localmente no runner, executa smoke e bloqueia achados altos e críticos conforme o
workflow atual. A entrada do índice está em `0.4.0`, com status
`manifest-approved` e destino Docker Hub proposto. Resolver a candidata e o
destino antes de declarar uma versão instalável.
[Configuração](../../src/percival_agentmail_mcp/config.py) · [Dockerfile](../../Dockerfile) ·
[CI](../../.github/workflows/ci.yml) · [Entrada do índice](../../../pblabs-mcp-index/servers/agentmail/pblabs.app.yaml)

## Perfil de execução e mudanças

- [x] **1.1 · Padronizar os arquivos de credenciais.** Usar
  `AGENTMAIL_API_KEY_FILE` e `AGENTMAIL_INBOX_ID_FILE`, com destinos
  `/app/.secrets/agentmail_api_key` e `/app/.secrets/agentmail_inbox_id`.
  Conferir leitura pelo UID/GID 1000 e a montagem individual somente leitura
  no Engine e, na integração do Plano 18, pelo broker. O perfil gerenciado usa apenas essas referências, com os valores
  fora do ambiente do container e da configuração do agente. Preservar e
  documentar a precedência existente de valores literais para desenvolvimento.
  Exercitar arquivos ausentes, inválidos, ilegíveis e válidos. Conferir a redação
  de chave, identidade da caixa e respostas do provedor em erros e logs.
- [x] **1.2 · Fixar o perfil de rede e readiness.** Executar com rede bridge e
  egress necessário ao AgentMail, sem binds de dados ou de workspace. Tratar
  configuração faltante antes do startup no gestor. Qualificar o timeout de
  startup e respostas para indisponibilidade, credencial recusada e caixa
  inválida. Em CI, usar o double existente e distinguir o resultado da
  verificação do provedor. Em ambiente autorizado, testar a caixa dedicada com
  `mail_get_status` e leitura segura. Nenhum envio de mensagem compõe o smoke.
  [Lifespan do servidor](../../src/percival_agentmail_mcp/server.py) ·
  [Controles do perfil](../../docker-compose.yml)
- [x] **1.3 · Qualificar parada e troca de configuração.** Verificar stdio com
  stdout exclusivo do protocolo, um init e encerramento por EOF, SIGINT e
  SIGTERM. O código dá até 2 s à chamada em curso e até 5 s ao fechamento
  do pool. Provar uma grace period efetiva com margem para esses limites no
  Engine, usando os 10 s da fixture Compose como referência, e entregar
  o requisito para confirmação pelo gestor no Plano 18. Reutilizar o
  relatório anterior onde aplicável e provar a entrega por arquivo no
  perfil novo. Para rotação e retorno de imagem, testar uma revisão
  descartável da configuração, preservando o acesso anterior até a validação.
  [Relatório de readiness](../../../positronic-bean-IaC/docs/reports/2026-10-26-percival-agentmail-mcp-iac-readiness-report.md)

### Evidência da etapa — 2026-12-28

Qualificação local no Engine 29.10.1, plataforma `linux/amd64`. A imagem
exercitada é `percival-agentmail-mcp:0.5.0-stage1-dirty`, ID
`sha256:e2f3d8de667642ce6164f3aa7bf2de820212fa0985d1a0f1d979ee17814f4c2c`,
rótulo de revisão `b59a31c841d274086188d7cb4b3c1687cf03f7f6-dirty`. Não é
pin de release: a etapa 2 reconstrói a partir do SHA limpo. O relato
completo fica no checkout local, fora da árvore pública.

| Prova | Resultado |
| --- | --- |
| Configuração ausente, stdin aberto | exit 1 em 1,22 s; zero chamadas ao provedor |
| Arquivos válidos, UID 1000, mounts somente leitura | `initialize`, 32 tools, `mail_get_status` online |
| 401 / 404 | exit 1 em 1,37 s; sem chave, caixa ou corpo do provedor nos logs |
| Provedor mudo, timeout 30 s | exit 1 em 92,99 s; 3 tentativas |
| EOF / SIGINT / SIGTERM com stdin aberto | exit 0; SIGTERM em 2,27 s, sem `SIGKILL` |
| Rotação e retorno de imagem | revisão anterior preservada; A e B voltaram a responder |
| Caixa dedicada, sem envio | `mail_get_status` online; leitura segura `active`; startup 1,56 s |

Requisito para confirmação pelo gestor no Plano 18, ainda não exercido
pelo broker:

- montar só os dois arquivos em `/app/.secrets/agentmail_api_key` e
  `/app/.secrets/agentmail_inbox_id`, individuais e somente leitura, lidos
  pelo UID/GID 1000; não colocar os valores no ambiente;
- não iniciar o container enquanto a configuração faltar;
- rede bridge com egress ao AgentMail, sem bind de dados ou de workspace;
- grace period de parada de pelo menos 10 s (o código reserva até 7 s);
- espera de startup maior que `3 × AGENTMAIL_TIMEOUT` mais a folga medida
  (92,99 s com o padrão de 30 s) quando o provedor não responde.

## Publicação da imagem no Docker Hub

- [ ] **2.1 · Preparar a candidata.** Confirmar a identidade canônica do GitHub e o
  repositório público oficial no Docker Hub antes de fixar os labels OCI e o workflow.
  Definir a versão em `pyproject.toml` para o SHA limpo selecionado. Usar somente
  `linux/amd64` no primeiro marco e registrar bases, lock, versão, revisão, plataforma
  e licença. Normalizar a tag Git `vX.Y.Z` para a tag OCI `X.Y.Z`. Se uma tag já
  publicada estiver associada a outros bytes, selecionar nova versão.
- [ ] **2.2 · Qualificar em CI.** Reusar os jobs de teste/build existentes. Rodar
  conformance MCP, scan de vulnerabilidades e segredos e gerar SBOM da candidata
  exata. Registrar a versão do scanner e do banco, a identidade do artefato e a
  disposição aplicável às descobertas. A CI de mudanças faz build local no runner.
  O caminho de publicação usa a tag autorizada, workflow protegido e credencial
  com escopo de push apenas para o destino aplicável no ambiente de release.
- [ ] **2.3 · Publicar a candidata autorizada.** Promover a imagem qualificada pelo
  workflow protegido. Vincular o artefato que passou nos gates ao manifesto OCI
  efetivamente publicado. Registrar repositório, tag, digest publicado e, quando
  aplicável, digest do manifesto da plataforma e image ID em campos próprios.
  Reter a procedência do build conforme o workflow de release.
  Se o pipeline reconstruir a imagem para a release, aplicar os gates aos bytes
  dessa build. A decisão de Bill pode cobrir o lote e a promoção do índice.
- [ ] **2.4 · Homologar o pull público.** Em Engine limpo, fazer pull anônimo pelo
  digest e pela plataforma do produto, verificar labels e executar
  `initialize`, `tools/list` e a prova de origem abaixo, com o perfil da
  imagem aplicado diretamente no Engine. Reusar o resultado
  no contrato de release e conservar os digests necessários para rollback.
  Classificar erros de acesso/digest e repetir HTTP 429 com backoff limitado
  sobre o mesmo pin. [Plano 3 da IaC](../../../positronic-bean-IaC/docs/plans/03-loja-mcp-docker-hub.md#3-publicar-no-docker-hub)

## Metadados reutilizados pelo instalador e pela futura loja

- [ ] **3.1 · Fechar os metadados de distribuição.** Reusar as entradas no
  `pblabs-mcp-index`, o schema externo de `server.json` pinado em
  `2025-12-11` e a extensão operacional `pblabs.app.yaml` 0.2. Conferir
  identidade MCP e de catálogo, publisher, licença, versão, transporte `stdio`,
  pacote `oci` com referência por digest, plataforma e parâmetros do perfil.
  Na ficha, documentar efeitos das tools, mounts, rede, segredos por
  referência, atualização e restauração. Registrar somente compatibilidade exercitada.
- [ ] **3.2 · Entregar a ficha de release ao Percival.** Registrar ID estável,
  referência OCI, versão, digest, plataforma, perfil efetivo e evidências da
  etapa 2. Entregar à fase 1 do Plano 18 antes da refatoração do runtime e
  manter a referência para o Plano 19. O bundle atestado por `positronic-apps`
  fixa o digest do Docker Hub diretamente.
- [ ] **3.3 · Qualificar e promover a entrada na loja.** Após a entrega de
  origem, provar a aquisição e a instalação pelo gestor com snapshot isolado
  e pinado, conforme os Planos 3 e 4 da IaC. Reusar as provas de runtime que
  se aplicarem ao mesmo digest e perfil. A promoção registra a versão
  homologada em `review.status: approved` e `approved_release`, atualiza
  `catalog.yaml` e valida `catalog.py --check`, os hashes e a suíte do índice.
  Docker MCP Catalog e GitHub Pages são canais opcionais.
  [Contrato do app](../../../positronic-bean-IaC/docs/mcp-app-contract.md) ·
  [Índice PBLabs](../../../pblabs-mcp-index/README.md) ·
  [Distribuição do bundle](../../../positronic-apps/README.md) ·
  [Plano 19](../../../nanobot/docs/plans/19-2026-12-28-percival-instalador-mcps-incluidos.md)

## Aceite específico

- [ ] **Origem.** A imagem pública passa conformance stdio e a leitura segura de caixa na
  fixture. A receita Docker confirma os dois mounts somente leitura,
  ausência de bind de dados, timeout de startup e encerramento normal. Registrar
  separadamente a evidência de uso com provedor quando autorizada.
- [ ] **Integração no Percival.** A imagem adquirida pelo instalador fica pendente sem contêiner ativo na
  ausência de configuração. Configuração válida pelo gestor habilita
  `mail_get_status` no agente. A desativação fecha a sessão, retira as tools e
  preserva as referências de credenciais para reativação.
- [ ] **Metadados e loja.** A ficha de release reconcilia a versão do produto e a do índice. Atualizar
  as declarações `*_FILE` e os mounts da entrada e preservar o perfil
  stateless. O mesmo digest homologado aparece no catálogo promovido e na
  composição encaminhada ao instalador.
