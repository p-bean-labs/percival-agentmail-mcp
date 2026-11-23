# Pinagem da candidata 0.5.0 no agente Positronic

**Scope:** pinagem local da imagem candidata 0.5.0 no servidor MCP
`agentmail` do agente Positronic, para testes. Nenhuma imagem foi
publicada, nenhum registro MCP foi alterado, nenhuma caixa de entrada
real foi modificada. A operação foi autorizada por Bill em 2026-11-23 e
seguiu as interfaces previstas: `positronic mcp server` e a API do
servidor Positronic.

## Candidato

| Item | Valor |
|---|---|
| Commit | `d7eb1f44552e2d871f3b98c41670f64456ee573a` |
| Versão | `0.5.0` |
| Image ID | `sha256:60b0e87165943259fa47f85d84524c8285b4f67035fd61ee56bc4942dbb2f9ec` |
| Plataforma | `linux/amd64` |
| Rótulo OCI | `image.version=0.5.0`, `image.revision=d7eb1f4…` |

A evidência de build, smoke e segurança da imagem está em
[2026-11-23-agentmail-0.5.0-image-validation.md](./2026-11-23-agentmail-0.5.0-image-validation.md).

## Passos, pela ordem

1. **Autorização da imagem local.** `positronic mcp server local-images`
   leu a revisão 28. `positronic mcp server authorize-local
   sha256:60b0e87… 28` autorizou o image ID completo; a lista de
   imagens autorizadas passou para a revisão 29. A imagem anterior
   (`sha256:49112692cbdc…`, 0.4.0) continuou autorizada, preservando o
   rollback.
2. **Pin no servidor.** `positronic mcp server update-image agentmail
   sha256:60b0e87… 20`, com a revisão 20 relida antes da mutação. A
   revisão do servidor passou para 21 e o `configurationId` mudou: a
   configuração anterior ficou inválida.
3. **Reaplicação da configuração.** `positronic mcp server configure
   agentmail 0` — a posição é a revisão da *configuração*, não a do
   servidor; sem configuração válida ela é 0. A configuração foi
   reaplicada com a mesma postura anterior: rede `bridge`, o arquivo de
   segredos do host montado em `/app/.env` somente leitura,
   `AGENTMAIL_ENV_FILE` por referência e nenhum valor literal.
4. **Refresh da lista de comandos aprovados do executor.** A imagem
   nova não podia ser adquirida: o `executor-policy.json` do
   deployment fixava o command antigo, e o executor carrega essa lista
   apenas no startup. O arquivo foi **derivado do estado do gestor**,
   com o mesmo gerador que `operate.py prepare` usa no deployment
   (`ManagedServers.registry()` + `config()` + `command()` para cada
   servidor ativado) — nenhuma escrita manual e nenhuma assinatura
   fabricada. O diff contra o arquivo anterior mostrou só o image ID do
   `agentmail` trocado, mais duas correções de deriva que já existiam
   antes desta operação: `deep-research` e `osm` apontavam para image
   IDs antigos no arquivo, enquanto o registo do gestor já tinha os
   novos. Todos os quatro image IDs envolvidos estão autorizados no
   registo de imagens locais e presentes no Engine. O arquivo anterior
   foi preservado como
   `executor-policy.json.bak-20261123T183805Z`, e o serviço
   `positronic-docker-executor.service` foi reiniciado para carregar a
   lista nova.
5. **Reconciliação.** A rota autorizada do servidor,
   `POST /experimental/positronic/mcp/managed/command` com
   `{"action":"reconnect","id":"agentmail"}` e o token de operador,
   instrui o servidor a reavaliar o perfil gerido: ele fecha o cliente
   antigo e adquire uma execução nova com o command novo. A resposta
   foi `{"agentmail":{"status":"ready",…}}`.
6. **Allowlist completo.** Com a autorização explícita de Bill para
   testar a versão nova, o allowlist passou das 5 tools originais para
   as **32 tools** da superfície 0.5.0 (`configure` com a revisão de
   configuração 1 → 2), seguido de nova reconciliação.

## Estado final

| Item | Valor |
|---|---|
| Servidor | `agentmail`, escopo global, ativado |
| Revisão do servidor / da configuração | 21 / 2 |
| Imagem pinada | `sha256:60b0e87165943259fa47f85d84524c8285b4f67035fd61ee56bc4942dbb2f9ec` |
| Container ativo | `positronic-mcp-agentmail-0d9fa3b555d5` |
| Versão reportada pelo container | `Percival AgentMail MCP Server version 0.5.0` |
| Tools descobertas | 32, incluindo as oito de Calendar |
| Allowlist | 32 tools |
| Rede / montagem | `bridge`; `~/.positronic/mcp/secrets/agentmail.env` → `/app/.env`, somente leitura |

O audit registra `acquire succeeded` (execução partilhada) e
`tools-list succeeded` para o `agentmail` sobre a imagem nova. O
handshake MCP e a descoberta happen sobre o container gerido, com
credenciais reais de leitura.

## Pontos em aberto

- **Container 0.4.0 remanescente.** `positronic-mcp-agentmail-48441b145474`
  continua em execução com a imagem anterior. A sua execução é
  mantida por dois clientes vivos do servidor — os contextos
  `/home/bill/.positronic` e `/home/bill/Projects/cevap-unesp` — que
  ainda não renovaram o perfil. Derrotá-lo à força quebraria essas
  duas sessões, então foi preservado: o gestor o recolhe quando esses
  clientes fecham. A partir daí não há dois containers para o mesmo
  servidor.
- **Falhas pré-existentes.** `notes` e `khan-calendar` continuam a
  falhar com `configuration-resolution-failed` na resolução do perfil
  efetivo. A mesma falha aparece no audit de 2026-11-23T18:09:32Z,
  antes de qualquer alteração desta operação, e não decorre da
  pinagem. O `positronic mcp server recover-runs` reporta todas as
  execuções como `ambiguous` quando observationado de fora do processo
  dono — o servidor nativo é o dono das leases, e o CLI não tem como
  provar a vitalidade delas.
- **Rollback.** `positronic mcp server update-image agentmail
  sha256:49112692cbdc… <revisão>` repõe a imagem 0.4.0, que continua
  autorizada e presente no Engine; a lista de comandos aprovados do
  executor é re-derivada do estado do gestor e o serviço é reiniciado.

## Limite de efeito

O allowlist completo expõe ao agente as quatro mutações de Calendar
(`mail_create_calendar_event`, `mail_update_calendar_event`,
`mail_delete_calendar_event`, `mail_respond_to_calendar_event`) e o
envio de e-mail (`mail_send_email`). Essas operações atingem a caixa
de entrada real do provedor. A autorização é para testes e deve ser
revertida ao allowlist anterior quando a fase de testes terminar.
