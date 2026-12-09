"""Testes da API unificada (pytest + Flask test client, SQLite em memória).

Rode: pytest -q
"""
import pytest

from api import create_app
from api.models import db


@pytest.fixture()
def app():
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "SECRET_KEY": "test-secret",
            "JWT_SECRET_KEY": "test-jwt-secret",
        }
    )
    yield app


@pytest.fixture()
def client(app):
    return app.test_client()


def _register(client, email="cleiton@teste.com", password="senha123"):
    res = client.post(
        "/api/auth/register",
        json={"name": "Cleiton", "email": email, "password": password},
    )
    assert res.status_code == 201, res.get_json()
    return res.get_json()


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def _vehicle(client, headers, plate="ABC1D23"):
    res = client.post(
        "/api/vehicles",
        json={
            "name": "Honda CG 160",
            "model": "CG 160 Fan",
            "year": 2023,
            "plate": plate,
            "current_mileage": 10000,
        },
        headers=headers,
    )
    assert res.status_code == 201, res.get_json()
    return res.get_json()


def test_health_public(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"


def test_auth_required(client):
    res = client.get("/api/vehicles")
    assert res.status_code == 401


def test_register_login_flow(client):
    data = _register(client)
    assert "access_token" in data and "token" in data
    assert data["user"]["email"] == "cleiton@teste.com"
    assert "password_hash" not in data["user"]

    res = client.post(
        "/api/auth/login",
        json={"email": "cleiton@teste.com", "password": "senha123"},
    )
    assert res.status_code == 200
    assert res.get_json()["access_token"]

    res = client.post(
        "/api/auth/login",
        json={"email": "cleiton@teste.com", "password": "errada"},
    )
    assert res.status_code == 401


def test_vehicle_crud(client):
    data = _register(client)
    headers = _headers(data["access_token"])

    vehicle = _vehicle(client, headers)
    vehicle_id = vehicle["id"]
    assert vehicle["plate"] == "ABC1D23"
    assert vehicle["name"] == "Honda CG 160"

    res = client.get("/api/vehicles", headers=headers)
    assert res.status_code == 200
    assert len(res.get_json()) == 1

    res = client.put(
        f"/api/vehicles/{vehicle_id}",
        json={"name": "Honda CG 160 Titan", "plate": "ABC1D23", "current_mileage": 10500},
        headers=headers,
    )
    assert res.status_code == 200
    assert res.get_json()["name"] == "Honda CG 160 Titan"

    res = client.delete(f"/api/vehicles/{vehicle_id}", headers=headers)
    assert res.status_code == 200
    res = client.get("/api/vehicles", headers=headers)
    assert res.get_json() == []


def test_plate_validation(client):
    data = _register(client)
    headers = _headers(data["access_token"])
    res = client.post(
        "/api/vehicles",
        json={"name": "Moto", "plate": "PLACA-INVALIDA"},
        headers=headers,
    )
    assert res.status_code == 400
    assert res.get_json()["errors"]

    # Formato antigo também é aceito.
    res = client.post(
        "/api/vehicles",
        json={"name": "Moto", "plate": "ABC-1234"},
        headers=headers,
    )
    assert res.status_code == 201


def test_maintenance_config_defaults(client):
    data = _register(client)
    headers = _headers(data["access_token"])
    vehicle = _vehicle(client, headers)
    res = client.get(
        f"/api/vehicles/{vehicle['id']}/maintenance-config", headers=headers
    )
    assert res.status_code == 200
    configs = {c["service_type"]: c["interval_km"] for c in res.get_json()}
    assert configs["Troca de óleo"] == 3000
    assert configs["Pneus"] == 10000
    assert configs["Freios"] == 5000
    assert configs["Correia"] == 15000
    assert configs["Revisão geral"] == 6000


def test_service_mileage_bump_stats_alerts(client):
    data = _register(client)
    headers = _headers(data["access_token"])
    vehicle = _vehicle(client, headers)  # 10000 km
    vehicle_id = vehicle["id"]

    res = client.post(
        f"/api/vehicles/{vehicle_id}/services",
        json={
            "service_type": "Troca de óleo",
            "date": "2026-05-01",
            "mileage": 12000,
            "cost": 80.0,
            "notes": "Óleo 10W30",
        },
        headers=headers,
    )
    assert res.status_code == 201, res.get_json()
    service_id = res.get_json()["id"]

    # A km atual do veículo subiu para 12000.
    res = client.get(f"/api/vehicles/{vehicle_id}", headers=headers)
    assert res.get_json()["current_mileage"] == 12000

    # Alias estilo Node lista os serviços do veículo.
    res = client.get(f"/api/services/{vehicle_id}", headers=headers)
    assert res.status_code == 200
    assert len(res.get_json()) == 1

    res = client.get(f"/api/vehicles/{vehicle_id}/stats", headers=headers)
    stats = res.get_json()
    assert stats["total_services"] == 1
    assert stats["total_cost"] == 80.0
    assert stats["average_cost"] == 80.0
    assert stats["cost_by_type"]["Troca de óleo"] == 80.0

    res = client.get("/api/stats", headers=headers)
    assert res.get_json()["total_services"] == 1

    # Alerta: óleo trocado aos 12000 km, próximo aos 15000 km -> ok.
    res = client.get(f"/api/vehicles/{vehicle_id}/alerts", headers=headers)
    alerts = {a["service_type"]: a for a in res.get_json()}
    oleo = alerts["Troca de óleo"]
    assert oleo["last_service_km"] == 12000
    assert oleo["next_km"] == 15000
    assert oleo["status"] == "ok"

    # Excluir o serviço.
    res = client.delete(f"/api/services/{service_id}", headers=headers)
    assert res.status_code == 200


def test_cross_user_404(client):
    user1 = _register(client, email="um@teste.com")
    user2 = _register(client, email="dois@teste.com")
    vehicle = _vehicle(client, _headers(user1["access_token"]))

    # Usuário 2 não vê nem edita o veículo do usuário 1.
    res = client.get(f"/api/vehicles/{vehicle['id']}", headers=_headers(user2["access_token"]))
    assert res.status_code == 404
    res = client.delete(f"/api/vehicles/{vehicle['id']}", headers=_headers(user2["access_token"]))
    assert res.status_code == 404
    res = client.get(f"/api/vehicles/{vehicle['id']}/services", headers=_headers(user2["access_token"]))
    assert res.status_code == 404
