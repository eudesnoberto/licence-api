# Render com a API e o MySQL locais

O serviço https://licence-api-chei.onrender.com encaminha HTTP para
https://mysqlpro.epr.app.br. Somente a API no Windows conecta ao MySQL.
A disponibilidade do serviço Render depende da API local e do túnel.

## Configuração do serviço

Os logs deste serviço confirmaram runtime Docker. O Dockerfile atualizado
inicia Gunicorn com render_wsgi:app e usa a porta PORT fornecida pelo Render.

Em Settings, deixe o Docker Command vazio para usar o CMD do Dockerfile.
Se houver override antigo com python app.py, remova-o. Caso prefira um
Docker Command explícito, use:

    gunicorn --config gunicorn.conf.py render_wsgi:app

Para um serviço Python nativo, o Start Command correspondente é:

    cd api && gunicorn --config gunicorn.conf.py --bind 0.0.0.0:$PORT render_wsgi:app

No serviço Python nativo, o Build Command é:

    pip install -r api/requirements.txt

Em Environment, mantenha ou adicione:

| Key | Value |
|---|---|
| API_MODE | proxy |
| UPSTREAM_API_URL | https://mysqlpro.epr.app.br |
| SHARED_SECRET | Mesmo valor existente no api/.env do Windows |
| FLASK_ENV | production |

Mantenha também variáveis da plataforma, como PYTHON_VERSION, quando já configuradas.
O SHARED_SECRET autentica o IP encaminhado pelo proxy para preservar a detecção
de clones. Nenhum segredo deve ser copiado para documentos ou para o Git.

Depois de salvar a configuração e confirmar que a chave RSA e as credenciais
continuam no Windows, as variáveis antigas podem ser retiradas do Render:

- DB_TYPE
- Todas as variáveis MYSQL_*
- API_KEY
- REQUIRE_API_KEY
- REQUIRE_SIGNATURE
- LICENSE_SIGNING_PRIVATE_KEY_B64

A API no Windows continua precisando das suas credenciais atuais, da chave RSA
e das políticas de autenticação. O proxy encaminha os cabeçalhos enviados pelos
clientes e as respostas da API sem cadastrar usuários ou validar licenças localmente.

Os Secret Files antigos do Render ficam sem uso pelo proxy. Preserve uma cópia
protegida antes de remover materiais históricos. A chave RSA em uso no Windows
deve permanecer correspondente à chave pública dos clientes existentes.

## Aplicar e validar

Salve as variáveis e publique o commit com render_wsgi.py, render_proxy.py e
proxy_identity.py. A entrada precisa apontar para render_wsgi:app. No serviço Docker, use o CMD atualizado ou o Docker Command descrito acima.
A configuração render.yaml descreve o modo proxy, mas alterações em um serviço
criado manualmente também precisam ser feitas no painel.

Após o deploy, confirme:

    https://licence-api-chei.onrender.com/ping
    https://licence-api-chei.onrender.com/servers

/ping deve retornar HTTP 200 e status ok. /servers deve anunciar
https://mysqlpro.epr.app.br. Uma chamada sem parâmetros a /verify deve retornar
HTTP 400 e JSON indicando parâmetros ausentes. Isso confirma o encaminhamento,
sem usar dispositivos reais.

O proxy não repete automaticamente mutações em caso de timeout. Se a API local
ficar indisponível, retorna HTTP 502. Respostas de autenticação 401/403 são
preservadas. A assinatura RSA e o MySQL ficam na API local.

## Testes

Os testes de encaminhamento usam a biblioteca padrão e Flask:

    api/.venv/Scripts/python.exe -m unittest discover -s api -p test_render_proxy.py -v

A validação da API local e dos metadados assinados usa um banco separado:

    api/.venv/Scripts/python.exe scripts/validar_mysql_local.py

Também foi executada uma instância temporária do proxy local atravessando
HTTPS e o túnel público, com /ping e /servers HTTP 200, /verify HTTP 403
para cliente de teste sem API key e /admin/login HTTP 401 para conta inexistente.
