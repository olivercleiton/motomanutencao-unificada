"""Configuração da aplicação.

Tudo que é segredo vem de variável de ambiente. Os valores de
desenvolvimento abaixo só servem para rodar localmente sem .env —
nunca use os fallbacks em produção.
"""
import os

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _database_uri():
    """Resolve DATABASE_URL, convertendo postgres:// para postgresql://."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql://", 1)
        return url
    # Fallback local: SQLite em instance/motomanutencao.db
    instance_dir = os.path.join(BASE_DIR, "instance")
    os.makedirs(instance_dir, exist_ok=True)
    return "sqlite:///" + os.path.join(instance_dir, "motomanutencao.db")


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-troque-em-producao")
    JWT_SECRET_KEY = os.environ.get(
        "JWT_SECRET_KEY", "dev-jwt-secret-troque-em-producao"
    )
    SQLALCHEMY_DATABASE_URI = _database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # JWT válido por 30 dias (mesma validade usada na versão Node).
    JWT_ACCESS_TOKEN_EXPIRES = 30 * 24 * 60 * 60  # em segundos; ver __init__.py
