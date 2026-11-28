# Migração de assinatura RSA para licenças offline

## Objetivo

Esta branch prepara a emissão de tokens offline assinados com RSA-SHA256. O servidor guarda a chave privada; o cliente AutoHotkey contém somente a chave pública e verifica a assinatura antes de aceitar o cache.

## Compatibilidade

- O endpoint `/verify`, a resposta `allow/msg/config`, o fluxo de cadastro, os registros e as tabelas existentes foram mantidos.
- A assinatura compartilhada da requisição foi desativada por padrão (`REQUIRE_SIGNATURE=false`) para permitir a transição de clientes antigos e novos.
- A chave de API continua exigida por padrão (`REQUIRE_API_KEY=true`) e agora o cliente novo a envia no cabeçalho `X-API-Key`, não na URL.
- Mantenha `SHARED_SECRET` configurado no ambiente da API: ele ainda é usado para assinar os tokens de autenticação do painel administrativo.
- O MySQL local usa exclusivamente 127.0.0.1:3307. Os tokens offline continuam assinados com a chave RSA existente.

## MySQL Docker e chave existente

Consulte [o relatório da migração local](../RELATORIO_MIGRACAO_MYSQL_DOCKER.md).
Configure DB_TYPE=mysql, MYSQL_HOST=127.0.0.1, MYSQL_PORT=3307 e
MYSQL_SSL_ENABLED=false no api/.env. O banco utiliza o volume persistente
do compose.yaml. A API HTTP usa 127.0.0.1:3399 e o túnel mysqlpro.epr.app.br.

Preserve API_KEY, SHARED_SECRET e a chave RSA atual. O arquivo PEM existente
pode ser indicado em LICENSE_SIGNING_PRIVATE_KEY_FILE. A configuração
LICENSE_SIGNING_PRIVATE_KEY_B64 existente continua sendo aceita. A chave
privada deve ficar somente no servidor.

A variável REQUIRE_SIGNATURE controla a assinatura legada da requisição
online. A emissão e a validação RSA dos tokens offline continuam obrigatórias
para o cliente atual.

## Teste de leitura

Execute api/smoke_test_readonly.py com o Python da API. A ferramenta confere
a conexão local, executa SELECT 1 e uma contagem de dispositivos, e verifica
uma assinatura RSA em memória. Nenhum ID, credencial ou token é impresso.

A validação completa está em scripts/validar_mysql_local.py. Ela cria um
banco separado e utiliza contas e IDs de teste. A rota /verify atualiza
métricas e logs, portanto as licenças reais ficam fora desses testes.

## Política offline escolhida

- Não existe prazo de carência adicional: um token assinado de licença perpétua (`expires_at: null`) pode ser usado offline sem limite de tempo.
- Licenças com data de término continuam respeitando essa data mesmo offline.
- Um dispositivo bloqueado ou uma licença revogada só será conhecido pelo cliente quando voltar a consultar a API. Uso offline ilimitado não permite revogação remota instantânea.
- Tokens antigos assinados por HMAC não são aceitos pelo novo validador RSA. Cada cliente precisa conectar-se uma vez à API após a implantação para receber o novo token RSA.

## Ordem de implantação segura

1. Faça backup do MySQL/Aiven e confirme que o backup pode ser restaurado.
2. Cadastre a CA da Aiven como Secret File e configure `MYSQL_SSL_CA`.
3. Cadastre a mesma chave privada RSA como Secret File nos serviços que emitem tokens, sem colocá-la no GitHub.
4. Execute `python smoke_test_readonly.py` no ambiente de teste ou Shell autorizado. Ele não altera os dados.
5. Valide o cliente AHK em Windows com uma licença de teste isolada antes de usar a licença real.
6. Só depois revise a PR e planeje a publicação em produção.

## Itens que ainda exigem validação antes de produção

- Compilar/executar o AHK no Windows com AutoHotkey v1.1 e PowerShell compatível.
- Testar o fluxo completo do endpoint `/verify` com um dispositivo de teste controlado. Esse endpoint grava logs e métricas e pode bloquear em caso de detecção de clone.
- Testar o modo offline e failover dos servidores.
- A chave de API embutida no cliente já foi publicada no repositório público; trate-a como exposta e planeje sua rotação coordenada após atualizar os clientes. Não a rotacione isoladamente, pois os clientes antigos podem parar de validar.
- A configuração CORS, o proxy Cloudflare e os endpoints do dashboard não foram alterados nesta branch.
