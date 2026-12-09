"""Rotas da API — veículos, serviços, manutenção, estatísticas e alertas.

Todas as rotas (exceto /api/health) exigem JWT e são escopadas pelo
usuário do token: recursos de outro usuário retornam 404, nunca 403
com detalhes, e nunca vazam dados de terceiros.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from .models import MaintenanceConfig, Service, User, Vehicle, db
from .utils import (
    DEFAULT_MAINTENANCE_CONFIG,
    calculate_next_maintenance,
    format_brl,
    get_maintenance_status,
    match_maintenance_type,
    normalize_plate,
    validate_service_data,
    validate_vehicle_data,
)

api_bp = Blueprint("api", __name__)


# ---------------------------------------------------------------- helpers
def _user_id():
    return int(get_jwt_identity())


def _get_vehicle_or_404(vehicle_id):
    vehicle = Vehicle.query.filter_by(id=vehicle_id, user_id=_user_id()).first()
    if not vehicle:
        return None
    return vehicle


def _vehicle_payload(data):
    """Normaliza os aliases de campo das duas versões antigas."""
    brand = data.get("brand") or data.get("marca") or data.get("name")
    model = data.get("model") or data.get("modelo")
    name = data.get("name")
    if not name and (brand or model):
        name = f"{brand or ''} {model or ''}".strip()
    year = data.get("year", data.get("ano"))
    plate = data.get("plate") or data.get("placa")
    mileage = data.get(
        "current_mileage", data.get("mileage", data.get("quilometragem"))
    )
    return {
        "brand": (brand or "").strip() or None,
        "model": (model or "").strip() or None,
        "name": (name or "").strip(),
        "year": int(year) if year not in (None, "") else None,
        "plate": normalize_plate(plate) if plate else None,
        "current_mileage": float(mileage) if mileage not in (None, "") else 0.0,
    }


def _service_payload(data):
    service_type = (
        data.get("service_type") or data.get("type") or data.get("description")
    )
    description = data.get("description") or service_type
    raw_date = data.get("date")
    parsed_date = date.today()
    if raw_date:
        parsed_date = date.fromisoformat(str(raw_date)[:10])
    return {
        "service_type": (service_type or "").strip(),
        "description": (description or "").strip(),
        "date": parsed_date,
        "mileage": float(data.get("mileage") or 0),
        "cost": float(data.get("cost") or 0),
        "notes": data.get("notes"),
    }


def _seed_default_configs(vehicle):
    for service_type, interval_km in DEFAULT_MAINTENANCE_CONFIG.items():
        db.session.add(
            MaintenanceConfig(
                vehicle_id=vehicle.id,
                service_type=service_type,
                interval_km=interval_km,
                last_service_km=0,
            )
        )


def _update_maintenance_on_service(vehicle, service):
    """Atualiza km atual do veículo e a última km do tipo de manutenção."""
    if service.mileage and service.mileage > (vehicle.current_mileage or 0):
        vehicle.current_mileage = service.mileage
    matched = match_maintenance_type(service.service_type)
    if matched:
        config = MaintenanceConfig.query.filter_by(
            vehicle_id=vehicle.id, service_type=matched
        ).first()
        if config and service.mileage > (config.last_service_km or 0):
            config.last_service_km = service.mileage


def _compute_stats(services):
    total_cost = sum(s.cost or 0 for s in services)
    total_services = len(services)
    average_cost = total_cost / total_services if total_services else 0
    cost_by_type = defaultdict(float)
    for service in services:
        cost_by_type[service.service_type] += service.cost or 0
    # Média mensal dos últimos 6 meses.
    six_months_ago = date.today() - timedelta(days=180)
    recent_cost = sum(
        s.cost or 0 for s in services if s.date and s.date >= six_months_ago
    )
    return {
        "total_services": total_services,
        "total_cost": round(total_cost, 2),
        "total_cost_brl": format_brl(total_cost),
        "average_cost": round(average_cost, 2),
        "average_cost_brl": format_brl(average_cost),
        "cost_by_type": {k: round(v, 2) for k, v in sorted(cost_by_type.items())},
        "monthly_average_6m": round(recent_cost / 6, 2),
    }


# ---------------------------------------------------------------- health
@api_bp.route("/health", methods=["GET"])
def health():
    return jsonify(
        {
            "status": "ok",
            "message": "MotoManutenção API está funcionando",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    ), 200


# ---------------------------------------------------------------- vehicles
@api_bp.route("/vehicles", methods=["GET"])
@jwt_required()
def list_vehicles():
    vehicles = (
        Vehicle.query.filter_by(user_id=_user_id())
        .order_by(Vehicle.created_at.desc())
        .all()
    )
    return jsonify([v.to_dict() for v in vehicles]), 200


@api_bp.route("/vehicles", methods=["POST"])
@jwt_required()
def create_vehicle():
    data = request.get_json(silent=True) or {}
    errors = validate_vehicle_data(data)
    if errors:
        return jsonify({"errors": errors}), 400

    payload = _vehicle_payload(data)
    existing = Vehicle.query.filter_by(
        user_id=_user_id(), plate=payload["plate"]
    ).first()
    if existing:
        return jsonify({"error": "Já existe um veículo com essa placa."}), 400

    vehicle = Vehicle(user_id=_user_id(), **payload)
    db.session.add(vehicle)
    db.session.flush()  # obtém o id antes de criar as configs
    _seed_default_configs(vehicle)
    db.session.commit()
    return jsonify(vehicle.to_dict()), 201


@api_bp.route("/vehicles/<int:vehicle_id>", methods=["GET"])
@jwt_required()
def get_vehicle(vehicle_id):
    vehicle = _get_vehicle_or_404(vehicle_id)
    if not vehicle:
        return jsonify({"error": "Veículo não encontrado."}), 404
    return jsonify(vehicle.to_dict()), 200


@api_bp.route("/vehicles/<int:vehicle_id>", methods=["PUT"])
@jwt_required()
def update_vehicle(vehicle_id):
    vehicle = _get_vehicle_or_404(vehicle_id)
    if not vehicle:
        return jsonify({"error": "Veículo não encontrado."}), 404
    data = request.get_json(silent=True) or {}
    # Valida apenas os campos enviados, reaproveitando as regras.
    merged = {
        "brand": data.get("brand", data.get("marca", vehicle.brand)),
        "model": data.get("model", data.get("modelo", vehicle.model)),
        "name": data.get("name", vehicle.name),
        "year": data.get("year", data.get("ano", vehicle.year)),
        "plate": data.get("plate", data.get("placa", vehicle.plate)),
        "current_mileage": data.get(
            "current_mileage",
            data.get("mileage", data.get("quilometragem", vehicle.current_mileage)),
        ),
    }
    errors = validate_vehicle_data(merged)
    if errors:
        return jsonify({"errors": errors}), 400
    payload = _vehicle_payload(merged)
    if payload["plate"] != vehicle.plate:
        clash = Vehicle.query.filter_by(
            user_id=_user_id(), plate=payload["plate"]
        ).first()
        if clash:
            return jsonify({"error": "Já existe um veículo com essa placa."}), 400
    vehicle.name = payload["name"]
    vehicle.brand = payload["brand"]
    vehicle.model = payload["model"]
    vehicle.year = payload["year"]
    vehicle.plate = payload["plate"]
    vehicle.current_mileage = payload["current_mileage"]
    db.session.commit()
    return jsonify(vehicle.to_dict()), 200


@api_bp.route("/vehicles/<int:vehicle_id>", methods=["DELETE"])
@jwt_required()
def delete_vehicle(vehicle_id):
    vehicle = _get_vehicle_or_404(vehicle_id)
    if not vehicle:
        return jsonify({"error": "Veículo não encontrado."}), 404
    db.session.delete(vehicle)
    db.session.commit()
    return jsonify({"message": "Veículo removido."}), 200


# ---------------------------------------------------------------- services
@api_bp.route("/vehicles/<int:vehicle_id>/services", methods=["GET"])
@jwt_required()
def list_services(vehicle_id):
    vehicle = _get_vehicle_or_404(vehicle_id)
    if not vehicle:
        return jsonify({"error": "Veículo não encontrado."}), 404
    services = (
        Service.query.filter_by(vehicle_id=vehicle.id)
        .order_by(Service.date.desc(), Service.id.desc())
        .all()
    )
    return jsonify([s.to_dict() for s in services]), 200


@api_bp.route("/vehicles/<int:vehicle_id>/services", methods=["POST"])
@jwt_required()
def create_service(vehicle_id):
    vehicle = _get_vehicle_or_404(vehicle_id)
    if not vehicle:
        return jsonify({"error": "Veículo não encontrado."}), 404
    data = request.get_json(silent=True) or {}
    errors = validate_service_data(data)
    if errors:
        return jsonify({"errors": errors}), 400
    payload = _service_payload(data)
    service = Service(vehicle_id=vehicle.id, **payload)
    db.session.add(service)
    _update_maintenance_on_service(vehicle, service)
    db.session.commit()
    return jsonify(service.to_dict()), 201


@api_bp.route("/services/<int:service_id>", methods=["PUT"])
@jwt_required()
def update_service(service_id):
    service = (
        Service.query.join(Vehicle)
        .filter(Service.id == service_id, Vehicle.user_id == _user_id())
        .first()
    )
    if not service:
        return jsonify({"error": "Serviço não encontrado."}), 404
    data = request.get_json(silent=True) or {}
    merged = {
        "service_type": data.get(
            "service_type", data.get("type", service.service_type)
        ),
        "description": data.get("description", service.description),
        "date": data.get("date", service.date.isoformat()),
        "mileage": data.get("mileage", service.mileage),
        "cost": data.get("cost", service.cost),
        "notes": data.get("notes", service.notes),
    }
    errors = validate_service_data(merged)
    if errors:
        return jsonify({"errors": errors}), 400
    payload = _service_payload(merged)
    for key, value in payload.items():
        setattr(service, key, value)
    _update_maintenance_on_service(service.vehicle, service)
    db.session.commit()
    return jsonify(service.to_dict()), 200


@api_bp.route("/services/<int:service_id>", methods=["DELETE"])
@jwt_required()
def delete_service(service_id):
    service = (
        Service.query.join(Vehicle)
        .filter(Service.id == service_id, Vehicle.user_id == _user_id())
        .first()
    )
    if not service:
        return jsonify({"error": "Serviço não encontrado."}), 404
    db.session.delete(service)
    db.session.commit()
    return jsonify({"message": "Serviço removido."}), 200


@api_bp.route("/services/<int:vehicle_id>", methods=["GET"])
@jwt_required()
def list_services_compat(vehicle_id):
    """Alias estilo Node: GET /api/services/<vehicle_id> lista os serviços."""
    return list_services(vehicle_id)


# ------------------------------------------------------- maintenance config
@api_bp.route("/vehicles/<int:vehicle_id>/maintenance-config", methods=["GET"])
@jwt_required()
def list_maintenance_config(vehicle_id):
    vehicle = _get_vehicle_or_404(vehicle_id)
    if not vehicle:
        return jsonify({"error": "Veículo não encontrado."}), 404
    configs = MaintenanceConfig.query.filter_by(vehicle_id=vehicle.id).all()
    return jsonify([c.to_dict() for c in configs]), 200


@api_bp.route("/vehicles/<int:vehicle_id>/maintenance-config", methods=["POST"])
@jwt_required()
def upsert_maintenance_config(vehicle_id):
    vehicle = _get_vehicle_or_404(vehicle_id)
    if not vehicle:
        return jsonify({"error": "Veículo não encontrado."}), 404
    data = request.get_json(silent=True) or {}
    service_type = (data.get("service_type") or data.get("type") or "").strip()
    interval_km = data.get("interval_km")
    errors = []
    if not service_type:
        errors.append("Informe o tipo de serviço (service_type).")
    try:
        interval_value = int(interval_km)
        if interval_value <= 0:
            raise ValueError
    except (TypeError, ValueError):
        errors.append("Informe interval_km maior que zero.")
        interval_value = None
    if errors:
        return jsonify({"errors": errors}), 400
    config = MaintenanceConfig.query.filter_by(
        vehicle_id=vehicle.id, service_type=service_type
    ).first()
    if config:
        config.interval_km = interval_value
        if data.get("last_service_km") is not None:
            config.last_service_km = float(data["last_service_km"])
    else:
        config = MaintenanceConfig(
            vehicle_id=vehicle.id,
            service_type=service_type,
            interval_km=interval_value,
            last_service_km=float(data.get("last_service_km") or 0),
        )
        db.session.add(config)
    db.session.commit()
    return jsonify(config.to_dict()), 200


# ---------------------------------------------------------------- stats
@api_bp.route("/vehicles/<int:vehicle_id>/stats", methods=["GET"])
@jwt_required()
def vehicle_stats(vehicle_id):
    vehicle = _get_vehicle_or_404(vehicle_id)
    if not vehicle:
        return jsonify({"error": "Veículo não encontrado."}), 404
    services = Service.query.filter_by(vehicle_id=vehicle.id).all()
    result = _compute_stats(services)
    result["vehicle_id"] = vehicle.id
    return jsonify(result), 200


@api_bp.route("/stats", methods=["GET"])
@jwt_required()
def global_stats():
    vehicle_ids = [
        v.id for v in Vehicle.query.filter_by(user_id=_user_id()).all()
    ]
    services = (
        Service.query.filter(Service.vehicle_id.in_(vehicle_ids)).all()
        if vehicle_ids
        else []
    )
    return jsonify(_compute_stats(services)), 200


# ---------------------------------------------------------------- alerts
@api_bp.route("/vehicles/<int:vehicle_id>/alerts", methods=["GET"])
@jwt_required()
def vehicle_alerts(vehicle_id):
    vehicle = _get_vehicle_or_404(vehicle_id)
    if not vehicle:
        return jsonify({"error": "Veículo não encontrado."}), 404
    alerts = []
    configs = MaintenanceConfig.query.filter_by(vehicle_id=vehicle.id).all()
    for config in configs:
        next_km = calculate_next_maintenance(
            config.last_service_km, config.interval_km
        )
        remaining = next_km - (vehicle.current_mileage or 0)
        alerts.append(
            {
                "service_type": config.service_type,
                "interval_km": config.interval_km,
                "last_service_km": config.last_service_km,
                "current_mileage": vehicle.current_mileage,
                "next_km": next_km,
                "remaining_km": round(remaining, 1),
                "status": get_maintenance_status(
                    vehicle.current_mileage, next_km
                ),
            }
        )
    return jsonify(alerts), 200


# ---------------------------------------------------------------- users (self only)
@api_bp.route("/users/me", methods=["GET"])
@jwt_required()
def get_me():
    user = User.query.get_or_404(_user_id())
    return jsonify(user.to_dict()), 200


@api_bp.route("/users/me", methods=["DELETE"])
@jwt_required()
def delete_me():
    user = User.query.get_or_404(_user_id())
    db.session.delete(user)
    db.session.commit()
    return jsonify({"message": "Conta removida."}), 200
