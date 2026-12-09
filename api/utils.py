"""Validações e cálculos de manutenção (domínio da versão Flask).

Intervalos padrão (km) — mantidos da versão Flask original:
óleo 3000, pneu 10000, freios 5000, correia 15000, revisão 6000.
"""
import re
from datetime import date

# Intervalos padrão por tipo de serviço.
DEFAULT_MAINTENANCE_CONFIG = {
    "Troca de óleo": 3000,
    "Pneus": 10000,
    "Freios": 5000,
    "Correia": 15000,
    "Revisão geral": 6000,
}

# Palavras-chave para associar um serviço ao tipo de manutenção.
_SERVICE_KEYWORDS = {
    "Troca de óleo": ("oleo", "óleo", "oil"),
    "Pneus": ("pneu", "pneus", "tire"),
    "Freios": ("freio", "freios", "pastilha", "brake"),
    "Correia": ("correia", "corrente", "belt", "chain"),
    "Revisão geral": ("revis", "revisao", "revisão", "geral"),
}

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# Mercosul: ABC1D23 ; antiga: ABC-1234 ou ABC1234
_PLATE_MERCOSUL_RE = re.compile(r"^[A-Z]{3}[0-9][A-Z][0-9]{2}$")
_PLATE_ANTIGA_RE = re.compile(r"^[A-Z]{3}-?[0-9]{4}$")


def validate_email(email):
    return isinstance(email, str) and bool(_EMAIL_RE.match(email.strip()))


def normalize_plate(plate):
    """Normaliza a placa para maiúsculas, sem hífen."""
    if not isinstance(plate, str):
        return ""
    return plate.strip().upper().replace("-", "").replace(" ", "")


def validate_plate(plate):
    """Aceita Mercosul (ABC1D23) e formato antigo (ABC-1234 / ABC1234)."""
    normalized = normalize_plate(plate)
    return bool(
        _PLATE_MERCOSUL_RE.match(normalized)
        or _PLATE_ANTIGA_RE.match(normalized)
    )


def _to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def validate_vehicle_data(data):
    """Retorna a lista de erros (vazia = dados válidos)."""
    errors = []
    if not isinstance(data, dict):
        return ["Dados inválidos."]
    brand = data.get("brand") or data.get("marca") or data.get("name")
    plate = data.get("plate") or data.get("placa")
    if not brand:
        errors.append("Informe a marca (brand/marca) ou o nome (name) do veículo.")
    if not plate:
        errors.append("Informe a placa (plate/placa).")
    elif not validate_plate(plate):
        errors.append(
            "Placa inválida. Use o formato Mercosul (ABC1D23) ou antigo (ABC-1234)."
        )
    year = data.get("year", data.get("ano"))
    if year is not None and year != "":
        year_int = _to_int(year)
        if year_int is None or year_int < 1900 or year_int > 2100:
            errors.append("Ano inválido.")
    mileage = data.get("current_mileage", data.get("mileage", data.get("quilometragem")))
    if mileage is not None and mileage != "":
        if _to_float(mileage) is None or _to_float(mileage) < 0:
            errors.append("Quilometragem inválida.")
    return errors


def validate_service_data(data):
    """Retorna a lista de erros (vazia = dados válidos)."""
    errors = []
    if not isinstance(data, dict):
        return ["Dados inválidos."]
    service_type = (
        data.get("service_type") or data.get("type") or data.get("description")
    )
    if not service_type:
        errors.append("Informe o tipo de serviço (service_type/type).")
    date_value = data.get("date")
    if date_value:
        try:
            date.fromisoformat(str(date_value)[:10])
        except ValueError:
            errors.append("Data inválida. Use o formato YYYY-MM-DD.")
    mileage = data.get("mileage")
    if mileage is not None and mileage != "":
        if _to_float(mileage) is None or _to_float(mileage) < 0:
            errors.append("Quilometragem inválida.")
    cost = data.get("cost")
    if cost is not None and cost != "":
        if _to_float(cost) is None or _to_float(cost) < 0:
            errors.append("Custo inválido.")
    return errors


def match_maintenance_type(service_type):
    """Associa um serviço digitado livremente a um tipo de manutenção padrão."""
    if not service_type:
        return None
    text = service_type.strip().lower()
    for label, keywords in _SERVICE_KEYWORDS.items():
        if text == label.lower():
            return label
        if any(keyword in text for keyword in keywords):
            return label
    return None


def calculate_next_maintenance(last_service_km, interval_km):
    """Próxima quilometragem em que o serviço deve ser feito."""
    return float(last_service_km or 0) + float(interval_km or 0)


def get_maintenance_status(current_mileage, next_km):
    """Status da manutenção: due (vencida), soon (próxima) ou ok.

    'soon' = faltam 500 km ou menos para a próxima manutenção.
    """
    remaining = float(next_km) - float(current_mileage or 0)
    if remaining <= 0:
        return "due"
    if remaining <= 500:
        return "soon"
    return "ok"


def format_brl(value):
    """Formata um número como moeda brasileira: R$ 1.234,56."""
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        number = 0.0
    formatted = f"{number:,.2f}"  # 1,234.56
    formatted = formatted.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatted}"
