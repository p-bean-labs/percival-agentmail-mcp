# Pinagem da imagem com a delimitação de `preview` no agente Positronic

**Escopo:** construção de uma imagem local com a correção de segurança do
`preview` e pinagem no servidor MCP `agentmail` do agente Positronic, para
testes. Nenhuma imagem foi publicada, nenhum registo MCP foi alterado, nenhuma
caixa de entrada real foi modificada. A operação foi autorizada por Bill em
2026-11-23 e seguiu as interfaces previstas: `positronic mcp server` para o
gestor e o helper oficial de reconciliação do runtime nativo.

## Candidata

| Item | Valor |
|---|---|
| Commit | `df83bf7b56b43a3b471d89ea75407c523fdf01ff` |
| Versão | `0.5.0` |
| Image ID | `sha256:808d51da4ae6e866046e7bc148194ef63b764b0ba6ca29b674aa7b632ee7295d` |
| Plataforma | `linux/amd64` |
| Rótulo OCI | `image.version=0.5.0`, `image.revision=df83bf7` |
| Tag local | `percival-agentmail-mcp:0.5.0-preview-fencing-df83bf7` |

A imagem carrega a correção de segurança do `preview` (o commit da correção é
`12d1dee`; o commit do cabeçalho é o de encerramento do plano). A versão
continua `0.5.0`: o corte de versão é uma etapa separada e continue sem
autorização específica — o que distingue esta candidata da candidata 0.5.0
anterior é o `image.revision` e o image ID, não a etiqueta de versão.

## Validação da imagem (offline)

| Checagem | Comando | Resultado |
|---|---|---|
| Versão | `docker run --rm <image> --version` | exit 0 — `Percival AgentMail MCP Server version 0.5.0` |
| Configuração ausente | `docker run --rm <image>` | exit 1 — mensagem sanitizada, **sem traceback** |
| Conformidade MCP stdio | `scripts/docker-ci-conformance.py --mock-agentmail` | passou — `initialize` + `tools/list` + `mail_get_status`, **32 tools** |
| UID efetivo | `docker run --entrypoint python` | `uid 1000 gid 1000` |
| Contrato do container | `docker image inspect` | `linux/amd64`, user `app`, entrypoint only, **sem portas expostas, sem healthcheck, sem TTY** |
| Fuso IANA | `docker run --network=none` | `America/Sao_Paulo` resolvido offline, UTC−03:00 |
| Segredos na imagem | `ls -A /app/.secrets` | vazio |
| Gate de vulnerabilidade | `trivy image --severity CRITICAL,HIGH --exit-code 1` | **exit 0 — zero achados** |
| Varredura completa | `trivy image --severity UNKNOWN,LOW,MEDIUM,HIGH,CRITICAL` | **zero achados em todas as severidades** |

Scanner Trivy 0.76.1, base de vulnerabilidades de 2026-11-23 07:04 UTC. O SBOM
CycloneDX 1.7 do mesmo image ID tem 146 componentes; SHA-256 do arquivo
`730a96b17c280ad9afbb3a1e6363eda96527ddb1b46b2a6bb9fee1adb277d7be`. Os
relatórios brutos ficaram fora do checkout, em
`/tmp/preview-fencing-image-evidence/`.

## Passos, pela ordem

1. **Autorização da imagem local.** `positronic mcp server local-images` leu
   a revisão 29. `positronic mcp server authorize-local
   sha256:808d51da… 29` autorizou o image ID completo; a lista de imagens
   autorizadas passou para a revisão 30. As 15 imagens anteriores continuam
   autorizadas, incluindo a candidata 0.5.0 anterior — o rollback foi
   preservado.
2. **Pin no servidor.** `positronic mcp server update-image agentmail
   sha256:808d51da… 21`, com a revisão 21 relida antes da mutação. A revisão
   do servidor passou para 22 e o `configurationId` mudou: a configuração
   anterior ficou inválida.
3. **Reaplicação da configuração.** `positronic mcp server configure
   agentmail 0` — a posição é a revisão da *configuração*, não a do servidor;
   sem configuração válida ela é 0. A configuração foi reaplicada com a
   mesma postura anterior: rede `bridge`, o arquivo de segredos do host
   montado em `/app/.env` somente leitura, `AGENTMAIL_ENV_FILE=/app/.env` por
   referência e nenhum valor literal. O allowlist foi reaplicado com as
   **32 tools** da superfície 0.5.0.
4. **Refresh da lista de comandos aprovados do executor.** A imagem nova não
   podia ser adquirida: o `executor-policy.json` do deployment fixava o
   command antigo, e o executor carrega essa lista apenas no startup. O
   arquivo foi **derivado do estado do gestor**, com o mesmo gerador que
   `operate.py prepare` usa no deployment (`ManagedServers.registry()` +
   `config()` + `command()` para cada servidor ativado) — nenhuma escrita
   manual e nenhuma assinatura fabricada. O diff contra o arquivo anterior
   mostrou **apenas o `agentmail`**: o image ID trocado e o hash
   `io.positronic.server=` derivado da nova configuração. Os outros cinco
   servidores ficaram inalterados — a deriva que a pinagem anterior teve de
   corrigir em `deep-research` e `osm` já não existe. O arquivo anterior foi
   preservado como `executor-policy.json.bak-20261124T000811Z`, e o serviço
   `positronic-docker-executor.service` foi reiniciado para carregar a lista
   nova.
5. **Reconciliação.** O helper oficial do runtime nativo
   (`positronic-serve-native.py … mcp-reconcile`) executou a reconciliação
   pela rota autorizada do servidor, com o token de operador lido do HOME
   **dentro do próprio processo** — o token não foi posto em URL, argumento,
   log ou ficheiro. A resposta foi `agentmail: ready`.

## Estado final

| Item | Valor |
|---|---|
| Servidor | `agentmail`, escopo global, ativado |
| Revisão do servidor / da configuração | 22 / 1 |
| `configurationId` | `d47f3956-6b53-4967-8e4d-bd8043595bd3` |
| Imagem pinada | `sha256:808d51da4ae6e866046e7bc148194ef63b764b0ba6ca29b674aa7b632ee7295d` |
| Container ativo | `positronic-mcp-agentmail-f9c7ca0e798f` |
| Versão reportada pelo container | `Percival AgentMail MCP Server version 0.5.0` |
| Tools descobertas | 32 |
| Allowlist | 32 tools |
| Rede / montagem | `bridge`; `~/.positronic/mcp/secrets/agentmail.env` → `/app/.env`, somente leitura |

O audit regista, para o `agentmail`: `mcp.server.image` committed,
`mcp.server.config` committed e o ciclo de vida `acquire` → `succeeded` com
`stage: tools-list` sobre a execução nova `f9c7ca0e-798f-…`. O handshake MCP
e a descoberta de tools ocorreram sobre o container gerido, com as credenciais
reais de leitura.

A verificação dentro do container confirmou o código em execução:
`format_fenced_preview` presente, `preview` cercado exatamente uma vez,
lista de destinatários preservada como lista e envelope intacto. Nenhuma
chamada à API do AgentMail foi feita por esta verificação.

## Rollback

`positronic mcp server update-image agentmail
sha256:60b0e87165943259fa47f85d84524c8285b4f67035fd61ee56bc4942dbb2f9ec
<revisão>` repõe a candidata 0.5.0 anterior, que continua autorizada e
presente no Engine. Depois, a configuração é reaplicada (ela fica inválida a
cada troca de imagem), a lista de comandos aprovados do executor é re-derivada
do estado do gestor e o serviço é reiniciado.

## Pontos em aberto

- **Container antigo.** O container `positronic-mcp-agentmail-c343836696ed`
  (imagem 0.5.0 anterior) foi recolhido pelo gestor na reconciliação; hoje há
  um único container para o `agentmail`.
- **Falhas pré-existentes.** `notes` e `khan-calendar` continuam em
  `configuration-resolution-failed`: as respetivas imagens não estão no Engine.
  A falha é anterior a esta operação e os comandos deles no
  `executor-policy.json` não foram alterados por ela.
- **Rollback não exercitado.** O caminho de rollback foi conferido por
  leitura (imagem autorizada e presente), não executado.

## Limite de efeito

O allowlist completo expõe ao agente as quatro mutações de Calendar
(`mail_create_calendar_event`, `mail_update_calendar_event`,
`mail_delete_calendar_event`, `mail_respond_to_calendar_event`) e o envio de
e-mail (`mail_send_email`). Essas operações atingem a caixa de entrada real do
provedor. A autorização é para testes e deve ser revertida ao allowlist
anterior quando a fase de testes terminar.
