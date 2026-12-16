"""HTTP-контракт ЛР №8 с заглушками вместо PostgreSQL."""

import json
import logging
from secrets import token_urlsafe
from uuid import UUID, uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.controller.auth import create_auth_dependency
from app.controller.errors import install_error_handlers
from app.controller.resources import create_resource_router
from app.domain.errors import ErrNotFound
from app.domain.models import User
from app.service.auth import AuthService

PROPERTIES = "/api/v1/properties"
INPUT = {
    "property_type_id": 1, "title": "Синтетическое жильё", "city": "Москва",
    "address": "Учебный адрес", "max_guests": 2, "base_nightly_price": 3000,
    "weekend_markup_percent": 20, "is_active": True,
}


class PropertiesStub:
    async def get(self, identifier):
        if identifier == 1:
            raise ErrNotFound("Объект не найден")
        try:
            raise ValueError("driver failure password=demo-db-secret")
        except ValueError as cause:
            raise RuntimeError("internal implementation marker") from cause

    async def delete(self, identifier, actor):
        assert identifier == 3 and actor.id == 1


class UsersStub:
    async def get_by_id(self, identifier):
        return User(id=identifier, role="host", email="test@example.invalid",
                    display_name="Хозяин", password_hash="synthetic")


@pytest.fixture
def client(caplog):
    caplog.set_level(logging.INFO, logger="stayrent.http")
    app = FastAPI()
    install_error_handlers(app, secrets=("demo-db-secret",))
    users = UsersStub()
    auth = AuthService(users, token_urlsafe(48), 3600)
    actor = User(id=1, role="host", email="test@example.invalid",
                 display_name="Хозяин", password_hash="synthetic")
    app.include_router(create_resource_router(PropertiesStub(), None, create_auth_dependency(auth)))
    with TestClient(app, headers={"Authorization": "Bearer " + auth.issue_token(actor)}) as http:
        yield http


def assert_error(response, caplog, status, code):
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    identifier = response.headers["X-Request-ID"]
    assert str(UUID(identifier)) == identifier == error["requestId"]
    assert error["timestamp"].endswith("Z")
    [record] = [json.loads(r.message) for r in caplog.records
                if r.name == "stayrent.http" and identifier in r.message]
    assert (record["requestId"], record["status"], record["code"]) == (identifier, status, code)
    assert error["code"] == code
    return error


def test_validation_returns_all_invalid_field_names(client, caplog):
    response = client.post(PROPERTIES, json=INPUT | {"base_nightly_price": 0, "title": "", "max_guests": -2})
    error = assert_error(response, caplog, 400, "VALIDATION_ERROR")
    assert {d["field"] for d in error["details"]} == {"base_nightly_price", "title", "max_guests"}


@pytest.mark.parametrize("route", [PROPERTIES + "/1", "/missing-route"])
def test_missing_resource_or_route(client, caplog, route):
    assert_error(client.get(route), caplog, 404, "NOT_FOUND")


def test_internal_error_logs_a_redacted_trace_with_same_id(client, caplog):
    response = client.get(PROPERTIES + "/2")
    client_text = response.text
    error = assert_error(response, caplog, 500, "INTERNAL_ERROR")
    assert error["message"] == "internal server error" and "details" not in error
    assert "internal implementation marker" not in client_text and "demo-db-secret" not in client_text
    log = next(json.loads(record.message)["trace"] for record in caplog.records
               if record.name == "stayrent.http" and error["requestId"] in record.message)
    assert all(text in log for text in ("Traceback", "ValueError", "RuntimeError", "internal implementation marker"))
    assert "demo-db-secret" not in log and "password=[redacted]" in log


@pytest.mark.parametrize("fields, field", [({"role": "host"}, "role"), ({"max_guests": "2"}, "max_guests"),
                                           ({"is_active": 1}, "is_active"), ({"base_nightly_price": "3000"}, "base_nightly_price")])
def test_bad_json_fields(client, caplog, fields, field):
    error = assert_error(client.put(PROPERTIES + "/3", json=INPUT | fields), caplog, 400, "MALFORMED_JSON")
    assert {detail["field"] for detail in error["details"]} == {field}


@pytest.mark.parametrize("content", ['{"title":', "null", "[]"])
def test_syntax_and_wrong_root_type(client, caplog, content):
    response = client.post(PROPERTIES, content=content, headers={"Content-Type": "application/json"})
    assert_error(response, caplog, 400, "MALFORMED_JSON")


def test_request_id_is_unique_and_present_on_empty_success(client):
    first = client.delete(PROPERTIES + "/3", headers={"X-Request-ID": str(uuid4())})
    second = client.delete(PROPERTIES + "/3")
    assert first.status_code == second.status_code == 204
    assert first.content == second.content == b""
    assert first.headers["X-Request-ID"] != second.headers["X-Request-ID"]
    assert all(UUID(r.headers["X-Request-ID"]).version == 4 for r in (first, second))
