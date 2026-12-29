# Ficha de origem — AgentMail 0.5.1

Revisão: 2026-12-29. Origem homologada para `linux/amd64`; a integração
pelo gestor e a promoção na loja têm aceite próprio.

| Campo | Valor |
| --- | --- |
| ID / nome MCP | `pblabs.percival-agentmail` / `io.github.p-bean-labs/percival-agentmail-mcp` |
| Publicador / licença | Positronic Bean Labs / MIT |
| Origem | [p-bean-labs/percival-agentmail-mcp](https://github.com/p-bean-labs/percival-agentmail-mcp), SHA `b95c8959c2e638c1d36b7dab0c2a47056a99f6b1`, tag Git `v0.5.1` |
| CI / release | [CI de main](https://github.com/p-bean-labs/percival-agentmail-mcp/actions/runs/52519528374) / [release e pull anônimo](https://github.com/p-bean-labs/percival-agentmail-mcp/actions/runs/52519923944) |
| Aquisição | `docker.io/pbeanlabs/percival-agentmail-mcp:0.5.1@sha256:addc49e7fd7b7e00937f7cccd49af2fa4d98aaa868337b8b1409b93b3d65c934` |
| Catálogo | `docker.io/pbeanlabs/percival-agentmail-mcp@sha256:addc49e7fd7b7e00937f7cccd49af2fa4d98aaa868337b8b1409b93b3d65c934` |
| Digest do manifesto amd64 | `sha256:addc49e7fd7b7e00937f7cccd49af2fa4d98aaa868337b8b1409b93b3d65c934` |
| Image ID da configuração na CI | `sha256:9440ac35b2c8e9852009d7380bc678942c263cb9365da6558fd0a4dda1ef07a4` |
| Retorno | Primeira release no Docker Hub; não há digest anterior homologado nesse registry. Reversão do bundle pertence ao Plano 19. |

## Perfil direto

Usar `stdio`, stdin aberto, sem TTY, sem portas nem healthcheck HTTP; stdout
é reservado a JSON-RPC. Executar com init, UID/GID 1000:1000, raiz somente
leitura, tmpfs `/tmp` de 64 MiB com `noexec,nosuid,nodev`, sem capabilities
e com `no-new-privileges`. A rede bridge deve permitir saída ao AgentMail.
Montar arquivos individuais, somente leitura, nos destinos abaixo; o gestor
passa os caminhos, nunca valores literais:

- `AGENTMAIL_API_KEY_FILE=/app/.secrets/agentmail_api_key`;
- `AGENTMAIL_INBOX_ID_FILE=/app/.secrets/agentmail_inbox_id`.

A superfície é de 32 tools e três prompts. Sem configuração, o gestor deve
manter o registro em **Aguardando configuração**, sem iniciar o contêiner.
A reserva para startup deve cobrir três tentativas do timeout de 30 s e
backoff: foram observados 92,53 s com provedor sem resposta. Reservar ao
menos 10 s para parada; SIGTERM levou 2,23 s. Não são necessários mounts
persistentes de dados ou workspace.

## Evidência

O job `publish` construiu e examinou a imagem que enviou, gerando manifesto,
SBOM CycloneDX, scan Trivy 0.76.1 e scans de segredos. O gate de
vulnerabilidades HIGH/CRITICAL passou com `ignore-unfixed: false`; a data
exata do banco original não foi registrada. O pull anônimo no job `verify`
comparou o image ID e repetiu o smoke pelo digest. A atestação do digest foi
publicada e `gh attestation verify` retornou sucesso.

Como prova complementar, Trivy 0.77.0 escaneou o mesmo digest em 2026-12-29
às 12:37:39 UTC, com banco atualizado em 2026-12-29 às 07:14:17 UTC:
zero HIGH/CRITICAL em pacotes do sistema e bibliotecas, incluindo não
corrigidas. Os registros, resultados e hashes estão em
[evidências 0.5.1](evidencias/agentmail-0.5.1/SHA256SUMS).

Em Engine Linux descartável 29.10.1, com `DOCKER_CONFIG` vazio, o pull
anônimo pelo pin passou. Sob o perfil direto, o double comprovou
`initialize`, `tools/list`, `mail_get_status`, leitura de informações da
caixa e saída por EOF; configuração ausente falhou de forma sanitizada em
1,22 s. O provedor sem resposta falhou de forma sanitizada em 92,53 s e a
parada por SIGTERM concluiu em 2,23 s, exit 0. No mesmo digest e perfil,
Bill autorizou usar a configuração AgentMail existente do Positronic:
`initialize`, 32 tools, `mail_get_status` online e `mail_get_inbox_info`
passaram, sem envio de mensagem. Nenhum conteúdo ou valor de credencial foi
registrado. Essa caixa é a configuração existente, não foi comprovada como
uma caixa dedicada a testes.

A verificação do lifecycle gerenciado e a compatibilidade com o broker
pertencem ao Plano 18; o uso dessa ficha não as antecipa.
