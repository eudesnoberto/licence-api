"""Validação real e isolada. Cria um banco protecao_validacao_* no MySQL local."""
import base64
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import uuid

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding

from mysql_local import ROOT, compose, import_sqlite
import config
import db

logging.disable(logging.CRITICAL)


def run():
    test_db = "protecao_validacao_" + uuid.uuid4().hex[:12]
    if not re.fullmatch(r"\w+", config.MYSQL_USER):
        raise RuntimeError("Usuario MySQL fora do formato esperado")
    sql = f"CREATE DATABASE `{test_db}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci; GRANT ALL ON `{test_db}`.* TO '{config.MYSQL_USER}'@'%';"
    compose("exec", "-T", "mysql", "sh", "-c",
            'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot', input=sql.encode())
    config.MYSQL_DATABASE = test_db
    config.ADMIN_BOOTSTRAP_ENABLED = False
    config.SMTP_ENABLED = False
    config.ENABLE_CLONE_DETECTION = False
    config.API_KEY = secrets.token_hex(32)
    config.SHARED_SECRET = secrets.token_hex(32)
    config.REQUIRE_API_KEY = True
    config.REQUIRE_SIGNATURE = False
    db._DB_INITIALIZED = False
    import_sqlite(ROOT / "api/license.db")
    try:
        import_sqlite(ROOT / "api/license.db")
    except RuntimeError:
        print("PASS destino ocupado rejeitado")
    else:
        raise AssertionError("Importacao repetida aceita")
    from app import app, _load_license_signing_key
    from proxy_identity import proxy_headers
    from app import get_client_ip
    signed = proxy_headers(config.SHARED_SECRET, "203.0.113.7")
    with app.test_request_context(headers={**signed, "CF-Connecting-IP": "198.51.100.1"}):
        assert get_client_ip() == "203.0.113.7"
    signed["X-EPR-Proxy-Signature"] = "invalid"
    with app.test_request_context(headers={**signed, "CF-Connecting-IP": "198.51.100.1"}):
        assert get_client_ip() == "198.51.100.1"
    print("PASS identidade autenticada do proxy; assinatura alterada recusada")
    key = _load_license_signing_key()
    ahk = (ROOT / "ahk-client/SOLUCAO_COM_REDUNDANCIA.ahk").read_text(encoding="utf-8-sig")
    modulus = int.from_bytes(base64.b64decode(re.search(r'<Modulus>([^<]+)</Modulus>', ahk)[1]), "big")
    assert modulus == key.public_key().public_numbers().n
    print("PASS chave RSA existente coincide com AHK")

    device_id = "TEST-DOCKER-" + uuid.uuid4().hex
    password = secrets.token_hex(20)
    username = "docker_test_" + uuid.uuid4().hex[:10]
    with db.get_conn() as conn:
        cur = db.get_cursor(conn)
        cur.execute("INSERT INTO devices(device_id,license_type,status,start_date,allow_offline) VALUES (?,?,'active',CURDATE(),1)", (device_id, 'vitalicia'))
        cur.execute("INSERT INTO admin_users(username,password_hash,must_change_password) VALUES (?,?,0)", (username, db._hash_admin_password(password)))
        conn.commit()
    with db.get_conn() as conn:
        cur = db.get_cursor(conn)
        cur.execute("UPDATE devices SET status='inactive' WHERE device_id=?", (device_id,))
        conn.rollback()
        cur.execute("SELECT status FROM devices WHERE device_id=?", (device_id,))
        assert cur.fetchone()['status'] == 'active'
    print("PASS PyMySQL insercao leitura rollback")

    client = app.test_client()
    assert client.get("/ping").status_code == 200
    assert client.get("/servers").status_code == 200
    assert client.post("/admin/login", json={"username": username, "password": "errado"}).status_code == 401
    login = client.post("/admin/login", json={"username": username, "password": password})
    assert login.status_code == 200 and login.json['token']
    assert client.get("/admin/devices", headers={"Authorization": "Bearer " + login.json['token']}).status_code == 200
    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    params = dict(id=device_id, version="1.0.0", ts=ts)
    assert client.get("/verify", query_string=params).status_code == 403
    headers = {"X-API-Key": config.API_KEY}
    assert client.get("/verify", query_string={**params, "ts": "20000101000000"}, headers=headers).status_code == 400
    absent = client.get("/verify", query_string={**params, "id": "NOT-REGISTERED-" + uuid.uuid4().hex}, headers=headers)
    assert absent.status_code == 403
    result = client.get("/verify", query_string=params, headers=headers)
    assert result.status_code == 200 and result.json["allow"]
    token = result.json["license_token"]
    key.public_key().verify(base64.b64decode(token["signature"]), token["payload_raw"].encode(), padding.PKCS1v15(), hashes.SHA256())
    try:
        key.public_key().verify(base64.b64decode(token["signature"]), b"alterado", padding.PKCS1v15(), hashes.SHA256())
    except InvalidSignature:
        pass
    else:
        raise AssertionError("Token adulterado aceito")
    assert json.loads(token["payload_raw"])["device_id"] == device_id
    config.REQUIRE_SIGNATURE = True
    assert client.get("/verify", query_string=params, headers=headers).status_code == 403
    sig = hashlib.sha256(f'{device_id}|1.0.0|{ts}|{config.SHARED_SECRET}'.encode()).hexdigest()
    assert client.get("/verify", query_string={**params, "sig": sig}, headers=headers).status_code == 200
    import threading
    from urllib.request import Request, build_opener, ProxyHandler
    from werkzeug.serving import make_server
    server = make_server("127.0.0.1", 0, app)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    base = f"http://127.0.0.1:{server.server_port}"
    from urllib.parse import urlencode
    opener = build_opener(ProxyHandler({}))
    def http(path, payload=None, query=None, headers=None):
        url = base + path + ("?" + urlencode(query) if query else "")
        body = json.dumps(payload).encode() if payload is not None else None
        request = Request(url, data=body, headers={"Content-Type": "application/json", **(headers or {})})
        with opener.open(request, timeout=10) as response:
            return response.status, json.load(response)
    try:
        assert http("/ping")[0] == 200
        assert http("/servers")[0] == 200
        assert http("/admin/login", payload={"username": username, "password": password})[0] == 200
        assert http("/verify", query={**params, "sig": sig}, headers=headers)[1]["allow"]
    finally:
        server.shutdown()
        worker.join(timeout=5)
        server.server_close()
    print("PASS ping servers admin/login painel verify HTTP API_KEY timestamp ID HMAC RSA e adulteracao")
    print("Banco isolado preservado:", test_db)
    return test_db


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        print("FAIL", type(exc).__name__)
        raise SystemExit(1)
