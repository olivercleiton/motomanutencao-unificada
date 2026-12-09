"""Modelos de dados — unificação das duas versões originais.

- User: da versão Flask (senha com hash) + JWT da versão Node.
- Vehicle: campos das duas versões (brand/model da Node, name/plate/
  current_mileage da Flask). A placa é única por usuário, não global.
- Service: campos da Flask (service_type, date, mileage, cost, notes).
- MaintenanceConfig: da Flask (intervalo por tipo de serviço).
"""
from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.now(timezone.utc)
    )

    vehicles = db.relationship(
        "Vehicle", backref="user", cascade="all, delete-orphan", lazy=True
    )

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        # Nunca expor o hash da senha.
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Vehicle(db.Model):
    __tablename__ = "vehicles"
    __table_args__ = (
        db.UniqueConstraint("user_id", "plate", name="uq_vehicle_user_plate"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    brand = db.Column(db.String(120), nullable=True)
    model = db.Column(db.String(120), nullable=True)
    year = db.Column(db.Integer, nullable=True)
    plate = db.Column(db.String(10), nullable=False)
    current_mileage = db.Column(db.Float, nullable=False, default=0)
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.now(timezone.utc)
    )
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    services = db.relationship(
        "Service", backref="vehicle", cascade="all, delete-orphan", lazy=True
    )
    maintenance_configs = db.relationship(
        "MaintenanceConfig",
        backref="vehicle",
        cascade="all, delete-orphan",
        lazy=True,
    )

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "name": self.name,
            "brand": self.brand,
            "model": self.model,
            "year": self.year,
            "plate": self.plate,
            "current_mileage": self.current_mileage,
            # Aliases de compatibilidade com o frontend antigo (Node).
            "mileage": self.current_mileage,
            "quilometragem": self.current_mileage,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class Service(db.Model):
    __tablename__ = "services"

    id = db.Column(db.Integer, primary_key=True)
    vehicle_id = db.Column(db.Integer, db.ForeignKey("vehicles.id"), nullable=False)
    service_type = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(255), nullable=True)
    date = db.Column(db.Date, nullable=False)
    mileage = db.Column(db.Float, nullable=False, default=0)
    cost = db.Column(db.Float, nullable=False, default=0)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.now(timezone.utc)
    )

    def to_dict(self):
        return {
            "id": self.id,
            "vehicle_id": self.vehicle_id,
            "service_type": self.service_type,
            # Alias de compatibilidade com a versão Node.
            "type": self.service_type,
            "description": self.description or self.service_type,
            "date": self.date.isoformat() if self.date else None,
            "mileage": self.mileage,
            "cost": self.cost,
            "notes": self.notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class MaintenanceConfig(db.Model):
    __tablename__ = "maintenance_configs"
    __table_args__ = (
        db.UniqueConstraint(
            "vehicle_id", "service_type", name="uq_config_vehicle_type"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    vehicle_id = db.Column(db.Integer, db.ForeignKey("vehicles.id"), nullable=False)
    service_type = db.Column(db.String(120), nullable=False)
    interval_km = db.Column(db.Integer, nullable=False)
    last_service_km = db.Column(db.Float, nullable=False, default=0)
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.now(timezone.utc)
    )

    def to_dict(self):
        return {
            "id": self.id,
            "vehicle_id": self.vehicle_id,
            "service_type": self.service_type,
            "interval_km": self.interval_km,
            "last_service_km": self.last_service_km,
        }
