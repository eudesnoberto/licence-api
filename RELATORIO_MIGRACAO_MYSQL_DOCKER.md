# Migração do MySQL para Docker local

Trabalho realizado em 28/11/2026 no projeto D:\Backup\protecao.

## Resultado

A API está configurada para MySQL 8.4 local em Docker Desktop. O contêiner
protecao-mysql-1 está saudável, com porta 127.0.0.1:3307 e volume persistente
protecao_mysql_data. A imagem disponível nesta máquina executou MySQL 8.4.8,
charset utf8mb4 e collation utf8mb4_unicode_ci, compatíveis com o criador de
tabelas atual.

A infraestrutura local, a recuperação disponível e a persistência foram
testadas. A recuperação do estado final da Aiven permanece pendente.
Os arquivos integracao_licencas.zip e integracao_licencas (2).zip também
foram examinados e não contêm exportações de banco.
O serviço remoto estava desligado; sua reativação, pagamento e exclusão
ficaram fora do trabalho.

## Dados recuperáveis

O arquivo api/license.db é um banco legado de dezembro de 2025. As cópias
examinadas tinham SHA-256 idêntico. Os SQLs das pastas antigas contêm
esquema e seed administrativo, sem exportação dos dispositivos e logs
recentes do MySQL remoto.

Foram recuperados os registros disponíveis:

| Tabela | Registros |
|---|---:|
| devices | 2 |
| blocked_devices | 0 |
| access_logs | 74 |
| license_history | 0 |
| admin_users | 1 |
| users | 1 |

As linhas foram comparadas integralmente antes do commit, mantendo IDs,
hashes de senha, datas, status e configurações. Nenhuma licença foi renovada
ou reemitida. Cadastros e alterações posteriores a dezembro de 2025 exigem
um dump recuperado da Aiven ou outro backup mais recente. IDs ausentes
desta recuperação parcial continuarão sem registro para validação online.

A tabela password_resets continua sendo criada sob demanda pelo fluxo
existente de recuperação de senha.

## Leitura e backup anteriores às alterações

Foram lidos 114 documentos, configurações e scripts aplicáveis. Foram
examinados app.py, db.py, config.py, license_service.py, email_service.py,
a configuração RSA do AHK, os requirements, Dockerfile, Procfile,
render.yaml, fly.toml, koyeb.toml, arquivos de ambiente e documentação.
Não foi encontrado AGENTS.md próprio na árvore.

O backup do estado de trabalho, incluindo banco e configurações originais,
está em D:\Backup\protecao_backup_mysql_docker_20261128_141222.
O inventário original tem 202 arquivos, com tamanho e SHA-256. A relação
completa encontra-se no inventario.json desse backup e em
inventario_migracao_mysql.json, na raiz do projeto.
Dependências reinstaláveis, caches, artefatos de compilação e metadados Git
foram excluídos da cópia. Os arquivos originais de banco e SQL foram preservados.

## Comparação das melhorias

Foram comparadas as pastas indicadas pelo usuário:

- protecao_backup_pre_correcao_20261108
- protecao_backup_mysql_docker_20261128_141222
- protecao_backup_20261108_164503
- protecao_backup_20261107_233952
- protecao_backup_20261107_232832
- licence-api-rsa

A base mantida foi protecao. Em comparação com licence-api-rsa, o app atual
tem funções posteriores para carregar a chave RSA, assinar tokens e fechar
conexões por requisição. O db.py atual já tinha inicialização idempotente
protegida por lock. O license_service.py atual contém ajuste posterior na
detecção de clones.

Durante a migração do banco, app.py e license_service.py mantiveram o SHA-256 da cópia anterior. Na etapa do túnel, app.py recebeu cache da chave RSA e configuração de API_HOST.
O AHK atual também permaneceu idêntico. As cópias antigas foram usadas para
comparação; apenas os dados do banco legado foram recuperados.
API_KEY, SHARED_SECRET, opções de autenticação, SMTP e chave RSA existente
foram preservados no ambiente. A chave pública do AHK coincidiu com o módulo
da chave privada efetivamente usada pela API. Nenhuma chave RSA foi criada.

## Arquitetura atual

A API Flask continua no Windows e acessa MySQL em 127.0.0.1:3307 usando PyMySQL.
Somente o banco está no Compose.
api/config.py carrega api/.env por caminho absoluto. MySQL local é o padrão.
Host remoto é recusado para evitar reconexão acidental à infraestrutura antiga.
MYSQL_SSL_ENABLED=false aplica-se à conexão exclusiva de loopback.

api/db.py espera SELECT 1 antes de inicializar o esquema, com prazo limitado.
As consultas, tipos de licença, autenticação, conexões por requisição e
formato dos tokens continuam no código existente.
ADMIN_BOOTSTRAP_ENABLED=false evita criar um administrador padrão durante
a recuperação de contas.

As senhas novas do MySQL estão em api/.env. As configurações remotas anteriores
ficaram no backup. api/.env e backups/ são ignorados pelo Git.
A .dockerignore também protege ambientes, bancos, dumps e chaves de cópia
inadvertida para uma imagem.

A lista anunciada por /servers contém https://mysqlpro.epr.app.br. A instância Render
não consegue acessar localhost deste Windows. Uma redundância futura exige
definir como as APIs alcançarão o mesmo serviço local sem publicar o MySQL.
O código do AHK e sua lista de fallback ficaram preservados.

## Compose completo

    name: protecao
    services:
      mysql:
        image: mysql:8.4
        restart: unless-stopped
        environment:
          MYSQL_DATABASE: ${MYSQL_DATABASE:?Configure api/.env}
          MYSQL_USER: ${MYSQL_USER:?Configure api/.env}
          MYSQL_PASSWORD: ${MYSQL_PASSWORD:?Configure api/.env}
          MYSQL_ROOT_PASSWORD: ${MYSQL_ROOT_PASSWORD:?Configure api/.env}
        command: ["--character-set-server=utf8mb4", "--collation-server=utf8mb4_unicode_ci"]
        ports:
          - "127.0.0.1:${MYSQL_PORT:-3307}:3306"
        volumes:
          - mysql_data:/var/lib/mysql
        healthcheck:
          test: ["CMD-SHELL", "MYSQL_PWD=\"$$MYSQL_PASSWORD\" mysql --protocol=TCP -h127.0.0.1 -u\"$$MYSQL_USER\" \"$$MYSQL_DATABASE\" -Nse 'SELECT 1' >/dev/null 2>&1"]
          interval: 5s
          timeout: 4s
          retries: 30
          start_period: 40s
    volumes:
      mysql_data:

## Arquivos modificados e adicionados

| Arquivo ou grupo | Alteração |
|---|---|
| compose.yaml | MySQL, volume, healthcheck e loopback |
| api/config.py | Caminho do ambiente e parâmetros locais |
| api/db.py | Espera do banco e controle de bootstrap |
| api/.env | Conexão local e novas senhas, preservando RSA e autenticação |
| api/.env.example e env.example | Exemplos sem segredos |
| iniciar-backend.ps1 | Sobe e aguarda o MySQL antes da API |
| scripts/mysql_local.py | Inicialização, status, backup e restauração protegida |
| scripts/validar_mysql_local.py | Testes reais de banco e API em banco separado |
| .gitignore e .dockerignore | Proteção de arquivos locais |
| README.md e oito guias históricos de MySQL/Render | Referência à configuração vigente e senhas de exemplo redigidas |
| CONFIGURAR_MYSQL_LOCAL.ps1 | Direcionamento ao Compose; configurador remoto arquivado |
| api/CONFIGURACAO_ASSINATURA_RSA.md | Orientação para preservar a chave existente |
| inventario_migracao_mysql.json | Inventário e comparação com cópias anteriores |
| RELATORIO_MIGRACAO_MYSQL_DOCKER.md | Este relatório |

Docker Desktop foi habilitado no login do usuário Windows. O estado anterior
foi salvo em backups/docker-desktop-settings-antes.json e
backups/docker-desktop-startup-antes.json. Um reboot completo do Windows
ainda precisa ser observado. O reinício real do contêiner foi testado.
A API e o túnel HTTPS mantêm seus próprios processos de inicialização.

## Iniciar e parar

No PowerShell:

    cd D:\Backup\protecao
    .\api\.venv\Scripts\python.exe .\scripts\mysql_local.py up
    .\api\.venv\Scripts\python.exe .\scripts\mysql_local.py status
    .\api\.venv\Scripts\python.exe .\scripts\mysql_local.py wait

Parar preservando o volume:

    .\api\.venv\Scripts\python.exe .\scripts\mysql_local.py stop

Iniciar a API pelo fluxo atual:

    .\iniciar-backend.ps1

Ou, com o banco já saudável:

    cd D:\Backup\protecao\api
    .\.venv\Scripts\python.exe app.py

A API nova foi iniciada em 127.0.0.1:3399, lendo api/.env. Um processo antigo na porta 5000 foi preservado. Os testes usaram um servidor HTTP temporário e preservaram os
processos existentes. app.py usa o servidor Flask já existente. Uma
implantação Windows permanente deve usar WSGI apropriado e preservar o
agendador de emails; isso não foi alterado nesta migração.

## Backup e restauração

    cd D:\Backup\protecao
    .\api\.venv\Scripts\python.exe .\scripts\mysql_local.py backup

O dump é consistente e gravado em backups/ sem imprimir senhas.
O primeiro arquivo validado foi protecao_20261128_142349_560017.sql.
Mantenha cópias protegidas em outro disco, pois o volume local depende
da integridade do computador.

Restaure primeiro em banco separado e vazio:

    .\api\.venv\Scripts\python.exe .\scripts\mysql_local.py restore-sql .\backups\protecao_20261128_142349_560017.sql --database protecao_restauracao

O script cria o banco separado se necessário, verifica se está vazio e
recusa dump que muda ou exclui bancos. Se houver erro de DDL, o destino
pode ficar parcial; preserve-o para análise e use outro banco vazio.
O banco principal é preservado. Antes de substituir dados existentes,
faça backup e obtenha autorização. Uma troca posterior de MYSQL_DATABASE
exige reiniciar a API.

Recuperar outro banco legado:

    .\api\.venv\Scripts\python.exe .\scripts\mysql_local.py import-sqlite .\api\license.db --database protecao_recuperacao

SQLite é usado exclusivamente como fonte de recuperação. A API permanece
configurada para MySQL.

Repetir os testes de integração:

    .\api\.venv\Scripts\python.exe .\scripts\validar_mysql_local.py

A validação cria um banco protecao_validacao_* separado, com IDs e contas
de teste, sem enviar emails. Os bancos de teste foram preservados para
inspeção. As licenças do banco principal ficaram fora desses testes.

## Resultados dos testes

| Teste | Resultado |
|---|---|
| Docker Desktop e Compose | Disponíveis no Windows |
| MySQL/healthcheck | MySQL 8.4.8 saudável |
| Porta | Somente 127.0.0.1:3307 |
| Volume | protecao_mysql_data em /var/lib/mysql |
| Backup legado | integrity_check retornou ok |
| Recuperação isolada | Todas as linhas e colunas comparadas antes do commit |
| Importação principal | 2 dispositivos, 1 admin, 1 usuário, 74 logs |
| Destino ocupado | Importação repetida recusada |
| PyMySQL | SELECT, INSERT, UPDATE e rollback aprovados |
| /ping e /servers | HTTP 200 |
| /admin/login | Conta de teste aprovada; senha errada recusada |
| /admin/devices | Token de administrador de teste aprovado |
| /verify | Licença vitalícia de teste aprovada; ID ausente recusado |
| API_KEY | Chave ausente recusada |
| Timestamp | Data expirada recusada |
| SHARED_SECRET | Assinatura ausente recusada; correta aprovada |
| RSA-SHA256 | Chave pública do AHK validou token; adulteração recusada |
| HTTP real | /ping, /servers, /admin/login e /verify aprovados em loopback |
| Backup/restore | Todas as contagens e hashes dos registros coincidiram |
| Reinício | Contêiner reiniciado, saudável e com os mesmos registros |
| Sintaxe | Dez arquivos Python analisados sem erro |
| Segredos | Campos de segurança preservados; .env/backups ignorados pelo Git |

A validação usou Flask e MySQL reais em banco isolado. Não foi executado
um novo ciclo da interface AHK no Windows. A compatibilidade criptográfica
foi conferida contra a chave pública do AHK atual.

## Pendências e problemas observados

- Os dados recentes da Aiven precisam de recuperação externa.
- Os SQLs antigos de esquema não recuperam as licenças recentes.
- A primeira inicialização do volume levou tempo. Conexões tentadas antes
  do healthcheck falharam e foram repetidas depois de o banco ficar saudável.
- Um teste HTTP inicialmente encontrou requests ausente no ambiente. A
  validação foi adaptada para a biblioteca padrão e depois passou.
- A API 3399 foi iniciada com a configuração atual. O processo antigo 5000 foi preservado.
- A URL pública foi testada em /ping e /servers com HTTP 200. Um reboot completo do Windows ainda precisa ser observado.
- Um dump recente deve ser restaurado em outro banco e comparado antes de
  escolher o banco definitivo. A recuperação parcial não substitui essa etapa.

## Relação exata de arquivos originais modificados

- .gitignore
- CONFIGURAR_MYSQL.md
- CONFIGURAR_MYSQL_LOCAL.md
- CONFIGURAR_MYSQL_LOCAL.ps1
- DEPLOY_RENDER_ATUALIZADO.md
- env.example
- EXPLICACAO_BANCO_DADOS.md
- GUIA_DEPLOY_MYSQL.md
- GUIA_DEPLOY_RENDER.md
- GUIA_REDUNDANCIA_DB.md
- iniciar-backend.ps1
- README.md
- SINCRONIZAR_BANCO_LOCAL_RENDER.md
- api/.env
- api/config.py
- api/CONFIGURACAO_ASSINATURA_RSA.md
- api/db.py

## Atualização da branch e túnel HTTP

A referência foi baixada da branch correcao-seguranca-rsa no commit c0cf1c1.
As mudanças de banco foram reaplicadas preservando as melhorias locais
de RSA e detecção de clones. O cache da chave RSA evita recarregar o PEM
a cada verificação. As ferramentas license_signing.py e smoke_test_readonly.py
da branch foram mantidas e adaptadas ao MySQL local. A chave existente é
preservada, com suporte ao mínimo de 2048 bits já aceito pela API local.

A API usa API_HOST=127.0.0.1 e PORT=3399. A rota cloudflared já existente
foi confirmada no arquivo ativo e preservada:

    - hostname: mysqlpro.epr.app.br
      service: http://127.0.0.1:3399

A origem local e o hostname público responderam /ping e /servers com HTTP 200.
O MySQL continua exclusivamente em 127.0.0.1:3307. O endereço do túnel
é da API HTTP de licenças.

A Cloudflare recusou o User-Agent padrão do urllib com erro 1010. Com
User-Agent EPR-Licence-Client/1.0, os endpoints públicos responderam
corretamente. Esse comportamento pertence ao Browser Integrity Check
da Cloudflare. Os testes não alteraram as regras da conta Cloudflare.

A publicação GitHub foi autorizada pelo usuário. Somente código, modelos
sem segredos, documentação e inventário são selecionados. Arquivos de
ambiente reais, bancos, dumps, tokens de licença e chaves privadas ficam locais.

O componente WinHTTP.WinHTTPRequest.5.1 usado pelo AHK também foi testado
no hostname público e recebeu HTTP 200 com status ok, usando sua configuração
padrão. O smoke test de leitura adaptado da branch atual passou no MySQL local.

## Serviço Render em modo de encaminhamento

Foi implementado render_wsgi:app como entrada do serviço Render. Em API_MODE=proxy,
essa entrada carrega apenas o encaminhador HTTP, sem importar db.py ou config.py.
Os parâmetros de banco antigos não são utilizados nesse modo.

As chamadas seguem por HTTPS até mysqlpro.epr.app.br. O IP original é assinado
com SHARED_SECRET e validado pela API local. Isso preserva a detecção de clones.
Apenas o processo local conecta ao MySQL e emite tokens RSA. O serviço
licence-api-chei.onrender.com depende do funcionamento da API e do túnel locais.

Sete testes do proxy passaram, assim como a validação de identidade assinada,
licenciamento e chamadas reais através do túnel. As instruções de implantação
e a lista exata de variáveis estão em CONFIGURAR_RENDER_PROXY.md.
A configuração do dashboard Render deve ser atualizada pelo proprietário.

Os logs do serviço Render confirmaram runtime Docker e a execução antiga de
python app.py. O Dockerfile foi atualizado para iniciar Gunicorn com
render_wsgi:app. O bind usa 0.0.0.0 e a variável PORT do ambiente.
O Blueprint também passou a declarar runtime Docker. A documentação
CONFIGURAR_RENDER_PROXY.md contempla tanto Docker Command quanto a
entrada alternativa para serviços Python nativos.
