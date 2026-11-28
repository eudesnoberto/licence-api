"""Testes de fumaça somente leitura para MySQL local e assinatura RSA.

Execute dentro da pasta api: python smoke_test_readonly.py
Não chama init_db(), não executa /verify e não altera registros.
"""
import sys
import base64

import config
from db import _get_mysql_connection
from license_signing import load_private_key, sign_payload
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding


def main():
    print("[1/3] Conferindo MySQL local...")
    if config.MYSQL_HOST not in {"127.0.0.1", "localhost", "::1"} or config.MYSQL_SSL_ENABLED:
        raise RuntimeError("Configure o MySQL Docker local.")
    print("[2/3] SELECT 1 e contagem de dispositivos...")
    conn = _get_mysql_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 AS ok")
            if cur.fetchone()["ok"] != 1:
                raise RuntimeError("SELECT 1 retornou resultado inesperado.")
            cur.execute("SELECT COUNT(*) AS total FROM devices")
            total = cur.fetchone()["total"]
        print(f"Conexão local OK. Registros em devices: {total} (nenhum registro foi alterado).")
    finally:
        conn.close()

    print("[3/3] Testando assinatura RSA local...")
    signature_b64 = sign_payload('{"smoke_test":"rsa-sha256"}')
    if not signature_b64:
        raise RuntimeError("Chave RSA não carregada; token offline não será emitido.")
    private_key = load_private_key()
    if private_key is None:
        raise RuntimeError("Chave RSA não carregada; token offline não será emitido.")
    private_key.public_key().verify(
        base64.b64decode(signature_b64, validate=True),
        b'{"smoke_test":"rsa-sha256"}',
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    print("Assinatura RSA-SHA256 criada e verificada com sucesso.")
    print("TESTE CONCLUÍDO: nenhuma licença, usuário ou tabela foi modificada.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"FALHA NO TESTE: {exc}", file=sys.stderr)
        raise
