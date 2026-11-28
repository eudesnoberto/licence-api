"""Encaminha HTTP do Render para a API local, sem conectar ao MySQL."""
import os
import socket
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, ProxyHandler, HTTPRedirectHandler, build_opener

from flask import Flask, Response, request
from werkzeug.middleware.proxy_fix import ProxyFix

from proxy_identity import proxy_headers

HOP_HEADERS = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
               "te", "trailer", "transfer-encoding", "upgrade", "host", "content-length",
               "proxy-connection", "forwarded", "x-forwarded-for", "x-real-ip", "cf-connecting-ip"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def create_proxy():
    upstream = os.environ.get("UPSTREAM_API_URL", "https://mysqlpro.epr.app.br").rstrip("/")
    parsed = urlsplit(upstream)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
        raise RuntimeError("UPSTREAM_API_URL deve ser uma origem HTTPS, sem credenciais ou caminho.")
    secret = os.environ.get("SHARED_SECRET", "").strip()
    if not secret:
        raise RuntimeError("Configure SHARED_SECRET com o mesmo valor da API local.")
    app = Flask(__name__, static_folder=None)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    @app.route("/", defaults={"path": ""}, methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
    @app.route("/<path:path>", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
    def forward(path):
        if request.host.split(":")[0].lower() == parsed.hostname.lower():
            return {"error": "Destino do proxy aponta para o proprio servico."}, 503
        target = upstream + "/" + quote(path, safe="/")
        if request.query_string:
            target += "?" + request.query_string.decode("ascii")
        connection_headers = {p.strip().lower() for p in request.headers.get("Connection", "").split(",")}
        blocked = HOP_HEADERS | connection_headers
        headers = {k: v for k, v in request.headers if k.lower() not in blocked and not k.lower().startswith(("x-epr-proxy-", "x-forwarded-"))}
        headers["User-Agent"] = "EPR-Licence-Proxy/1.0"
        headers["Accept-Encoding"] = "identity"
        headers.update(proxy_headers(secret, request.remote_addr))
        outbound = Request(target, data=request.get_data() or None, headers=headers, method=request.method)
        opener = build_opener(ProxyHandler({}), NoRedirect())
        try:
            try:
                upstream_response = opener.open(outbound, timeout=40)
            except HTTPError as error:
                upstream_response = error
            with upstream_response as response:
                body = response.read()
                response_connection = {p.strip().lower() for p in response.headers.get("Connection", "").split(",")}
                response_headers = [(k, v) for k, v in response.headers.items()
                                    if k.lower() not in HOP_HEADERS | response_connection]
                return Response(body, status=response.code, headers=response_headers)
        except (URLError, TimeoutError, socket.timeout):
            # Sem retry automatico de POST/DELETE para evitar repetir mutacoes.
            return {"error": "API local temporariamente indisponivel."}, 502

    return app
