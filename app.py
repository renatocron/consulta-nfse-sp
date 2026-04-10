#!/usr/bin/env python3
"""
NFSe Web UI — Consulta e download de XML da Prefeitura de São Paulo.
Protegido por HTTP Basic Auth.

Variáveis de ambiente:
  AUTH_USER  - usuário para acesso (default: admin)
  AUTH_PASS  - senha para acesso (obrigatório)
  PORT       - porta do servidor (default: 5000)
"""
import os
import functools
from flask import Flask, request, render_template, make_response, Response
import consultar_nfse

app = Flask(__name__)

AUTH_USER = os.environ.get("AUTH_USER", "admin")
AUTH_PASS = os.environ.get("AUTH_PASS", "")


def require_auth(f):
    @functools.wraps(f)
    def decorated(*args, **kwargs):
        auth = request.authorization
        if not auth or auth.username != AUTH_USER or auth.password != AUTH_PASS:
            return Response(
                "Acesso restrito. Informe usuário e senha.",
                401,
                {"WWW-Authenticate": 'Basic realm="NFSe Consulta"'},
            )
        return f(*args, **kwargs)
    return decorated


@app.route("/", methods=["GET"])
@require_auth
def index():
    return render_template("index.html")


@app.route("/consultar", methods=["POST"])
@require_auth
def consultar():
    numero = request.form.get("numero", "").strip()
    codigo = request.form.get("codigo", "").strip().upper()

    if not numero or not numero.isdigit():
        return render_template("index.html", error="Número da NF deve conter apenas dígitos.")
    if not codigo:
        return render_template("index.html", error="Código de verificação é obrigatório.")

    try:
        xml = consultar_nfse.consultar(numero, codigo)
    except Exception as e:
        return render_template("index.html", error=f"Erro ao consultar: {e}")

    response = make_response(xml.encode("utf-8"))
    response.headers["Content-Type"] = "application/xml; charset=utf-8"
    response.headers["Content-Disposition"] = f'attachment; filename="nfse_{numero}.xml"'
    return response


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
