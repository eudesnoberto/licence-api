> As chaves RSA existentes devem ser preservadas. A API e o banco agora são locais; consulte o relatório de migração na raiz.

# Configuração da assinatura RSA de licenças offline

A API aceita a chave privada por `LICENSE_SIGNING_PRIVATE_KEY_PEM`, por
`LICENSE_SIGNING_PRIVATE_KEY_B64` (PEM codificado em Base64) ou pelo arquivo
definido em `LICENSE_SIGNING_PRIVATE_KEY_FILE`. Sem configuração explícita de
arquivo, usa `/etc/secrets/license_signing_private.pem`, caminho padrão de
Secret Files do Render.

## Render

1. Em cada serviço que atende os clientes (`api.epr.app.br` e
   `licence-api-chei.onrender.com`), abra **Environment → Secret Files**.
2. Adicione um arquivo chamado `license_signing_private.pem` com o conteúdo da
   chave privada RSA que já está em uso. Preserve a correspondência com o AHK instalado.
   Certificados de conexões antigas podem ser arquivados. O MySQL local usa somente loopback.
3. Faça deploy dos mesmos arquivos de API nos dois serviços. O deploy aplica o
   Secret File e instala `cryptography` e `gunicorn` pelas dependências.
4. Confirme `/health`, `/servers` e uma verificação de licença autorizada. A
   resposta de `/verify` deve incluir `license_token.signature_alg` igual a
   `RSA-SHA256`.

Se a chave estiver ausente ou inválida, `/verify` não emite um token assinado e
retorna erro 503 para licenças autorizadas. A chave privada nunca deve entrar no
Git, no pacote distribuído ao cliente ou nos logs.

## Compatibilidade e segurança

O AHK RSA deve conter a chave pública correspondente à chave privada cadastrada
nos dois serviços. Os tokens são assinados sobre `payload_raw`, codificado em
UTF-8, usando RSA PKCS#1 v1.5 com SHA-256.

Para o cliente RSA migrado, configure `REQUIRE_SIGNATURE=false`: essa opção
desativa somente o HMAC legado da requisição online. A assinatura RSA dos tokens
offline permanece obrigatória para validar o token no cliente. Mantenha
`REQUIRE_API_KEY=true` e configure `API_KEY` igual à chave de compatibilidade
embutida no cliente. Essa chave pode ser extraída do AHK/EXE e não é uma prova de
que o cliente é confiável; não a reutilize para acesso administrativo.
