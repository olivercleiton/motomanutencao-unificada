"""Ponto de entrada único da MotoManutenção unificada.

- Expõe `app = create_app()` no nível do módulo (exigido pelo gunicorn:
  `gunicorn app:app`).
- Serve o frontend estático em / e os arquivos em /js, /css etc.
- Roda em 0.0.0.0:$PORT (Render) ou 5000 (local).
"""
import os

from flask import jsonify, send_from_directory

from api import create_app

app = create_app()

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


@app.route("/", methods=["GET"])
def index():
    return send_from_directory(STATIC_DIR, "index.html")


@app.route("/<path:path>", methods=["GET"])
def static_files(path):
    # Nunca servir arquivos estáticos para rotas da API.
    if path.startswith("api/"):
        return jsonify({"error": "Rota não encontrada."}), 404
    full_path = os.path.join(STATIC_DIR, path)
    if os.path.isfile(full_path):
        return send_from_directory(STATIC_DIR, path)
    return send_from_directory(STATIC_DIR, "index.html")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
