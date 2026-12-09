"""Autenticação — JWT + senha com hash (werkzeug).

Corrige os dois problemas das versões originais:
- Node: segredo JWT fixo no código e rotas de usuário sem autenticação.
- Flask (start_server.py): senha em texto puro, em dicionário em memória.

Retorna SEMPRE os dois campos `access_token` e `token` (mesmo valor)
para compatibilidade com os dois frontends antigos.
"""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token, get_jwt_identity, jwt_required

from .models import User, db
from .utils import validate_email

auth_bp = Blueprint("auth", __name__)


def _token_response(user):
    token = create_access_token(identity=str(user.id))
    return {
        "access_token": token,
        "token": token,
        "user": user.to_dict(),
    }


@auth_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    errors = []
    if not name:
        errors.append("Informe o nome.")
    if not validate_email(email):
        errors.append("Informe um e-mail válido.")
    if len(password) < 6:
        errors.append("A senha deve ter ao menos 6 caracteres.")
    if errors:
        return jsonify({"errors": errors}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({"error": "E-mail já cadastrado."}), 400

    user = User(name=name, email=email)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    response = jsonify(_token_response(user))
    response.status_code = 201
    return response


@auth_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    user = User.query.filter_by(email=email).first()
    if not user or not user.check_password(password):
        return jsonify({"error": "E-mail ou senha inválidos."}), 401

    return jsonify(_token_response(user)), 200


@auth_bp.route("/me", methods=["GET"])
@jwt_required()
def me():
    user_id = int(get_jwt_identity())
    user = User.query.get_or_404(user_id)
    return jsonify(user.to_dict()), 200
