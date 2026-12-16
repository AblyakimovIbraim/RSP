"""JWT, роли и владение через TestClient без PostgreSQL."""

from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from secrets import token_urlsafe
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import jwt
import pytest

from app.controller.auth import create_auth_dependency, create_auth_router
from app.controller.errors import install_error_handlers
from app.controller.resources import create_resource_router
from app.domain.errors import ErrAlreadyExists, ErrNotFound
from app.domain.models import Booking, Property, User
from app.service.auth import AuthService
from app.service.bookings import BookingService
from app.service.properties import PropertyService


class MemoryUsers:
    def __init__(self):
        self.items = {}

    async def create(self, data):
        if any(user.email == data.email for user in self.items.values()):
            raise ErrAlreadyExists("Запись уже существует")
        user = User(id=len(self.items) + 1, password_hash=data.password_hash, **data.model_dump())
        self.items[user.id] = user
        return user

    async def get_by_id(self, identifier):
        if identifier not in self.items:
            raise ErrNotFound("Пользователь не найден")
        return self.items[identifier]

    async def get_by_email(self, email):
        for user in self.items.values():
            if user.email == email:
                return user
        raise ErrNotFound("Пользователь не найден")


class Catalog:
    async def get_by_id(self, identifier):
        return Property(
            id=identifier, host_id=4, property_type_id=1, title="Синтетическое жильё",
            city="Москва", address="Учебный адрес", max_guests=2, base_nightly_price=Decimal(3000),
            weekend_markup_percent=Decimal(20), is_active=True,
        )


class Bookings:
    async def get_by_id(self, identifier):
        return Booking(
            id=identifier, property_id=1, guest_id=2, check_in=date(2035, 1, 10),
            check_out=date(2035, 1, 12), guest_count=1, status="pending", total_price=Decimal(6000),
            created_at=datetime(2035, 1, 1, tzinfo=timezone.utc),
        )


@pytest.fixture
def auth_case():
    users = MemoryUsers()
    auth = AuthService(users, token_urlsafe(48), 3600)
    catalog = Catalog()

    @asynccontextmanager
    async def transaction():
        yield SimpleNamespace(users=users, properties=catalog, bookings=Bookings())

    app = FastAPI()
    install_error_handlers(app)
    app.include_router(create_auth_router(auth))
    app.include_router(create_resource_router(
        PropertyService(catalog, transaction), BookingService(transaction), create_auth_dependency(auth),
    ))
    with TestClient(app) as client:
        yield client, auth, users


def account(client, **changes):
    values = {"email": "Guest@Example.COM", "password": token_urlsafe(24), "display_name": "Гость", "role": "guest"}
    values.update(changes)
    return values, client.post("/api/v1/auth/register", json=values)


def assert_error(response, status, code):
    assert response.status_code == status
    error = response.json()["error"]
    assert error["code"] == code and response.headers["X-Request-ID"] == error["requestId"]
    if status == 401:
        assert response.headers["WWW-Authenticate"] == "Bearer"
    return error


def test_registration_and_login(auth_case):
    client, auth, users = auth_case
    values, response = account(client)
    assert response.status_code == 201
    assert response.json() == {"id": 1, "email": "guest@example.com", "display_name": "Гость", "role": "guest"}
    assert users.items[1].password_hash.startswith("$argon2id$")
    assert users.items[1].password_hash != values["password"]
    login = client.post("/api/v1/auth/login", json={"email": "GUEST@example.com", "password": values["password"]})
    assert login.status_code == 200 and set(login.json()) == {"accessToken"}
    claims = jwt.decode(login.json()["accessToken"], auth.secret, algorithms=["HS256"])
    assert claims["sub"] == "1" and claims["role"] == "guest" and claims["exp"] - claims["iat"] == 3600


def test_protected_route_without_token_and_legacy_header(auth_case):
    client, _, _ = auth_case
    assert_error(client.get("/api/v1/bookings/10", headers={"X-Study-User": "2"}), 401, "UNAUTHORIZED")


def test_ordinary_user_cannot_create_property_type(auth_case):
    client, auth, users = auth_case
    assert account(client)[1].status_code == 201
    headers = {"Authorization": "Bearer " + auth.issue_token(users.items[1])}
    response = client.post("/api/v1/property-types", headers=headers, json={"name": "Учебный тип"})
    assert_error(response, 403, "FORBIDDEN")


def test_other_guest_booking_is_forbidden(auth_case):
    client, auth, users = auth_case
    assert account(client)[1].status_code == 201
    headers = {"Authorization": "Bearer " + auth.issue_token(users.items[1])}
    assert_error(client.get("/api/v1/bookings/10", headers=headers), 403, "FORBIDDEN")


@pytest.mark.parametrize("changes", [{"role": "admin"}, {"email": "invalid"}, {"password": "short"}])
def test_registration_validation(auth_case, changes):
    client, _, users = auth_case
    assert_error(account(client, **changes)[1], 400, "VALIDATION_ERROR")
    assert users.items == {}


@pytest.mark.parametrize("variant", ["expired", "missing_role", "role_changed"])
def test_invalid_claims(auth_case, variant):
    client, auth, _ = auth_case
    assert account(client)[1].status_code == 201
    now = datetime.now(timezone.utc)
    claims = {"sub": "1", "role": "guest", "iat": now - timedelta(minutes=2), "exp": now + timedelta(minutes=1)}
    if variant == "expired":
        claims["exp"] = now - timedelta(minutes=1)
    elif variant == "missing_role":
        del claims["role"]
    else:
        claims["role"] = "host"
    token = jwt.encode(claims, auth.secret, algorithm="HS256")
    assert_error(client.get("/api/v1/bookings/10", headers={"Authorization": "Bearer " + token}), 401, "UNAUTHORIZED")
