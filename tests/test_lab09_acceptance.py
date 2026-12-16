"""Приёмка А1–А8 на изолированном HTTP API и PostgreSQL stayrent_test."""

from datetime import datetime, timedelta
import json
import os
from secrets import token_urlsafe
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4
from zoneinfo import ZoneInfo

from argon2 import PasswordHasher
from psycopg import connect
import pytest


class Scenario:
    def __init__(self, base, db):
        self.base = base
        self.db = db
        self.marker = f"synthetic-lab09-{uuid4().hex}"

    def send(self, path, *, method="GET", data=None, token=None):
        headers = {"Content-Type": "application/json"} if data is not None else {}
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        request = Request(self.base + path, method=method, headers=headers,
                          data=json.dumps(data).encode() if data is not None else None)
        try:
            response = urlopen(request, timeout=8)
        except HTTPError as error:
            response = error
        with response:
            body = response.read()
            return response.status, response.headers, json.loads(body) if body else None

    def verify_error(self, label, result, status, code):
        actual, headers, body = result
        assert actual == status
        error = body["error"]
        assert error["code"] == code and headers["X-Request-ID"] == error["requestId"]
        if status == 401:
            assert headers["WWW-Authenticate"] == "Bearer"
        print(f"{label}: HTTP {status} {code}, requestId={error['requestId']}")
        return error

    def data(self, label, role="guest"):
        return dict(email=f"{self.marker}-{label}@example.com", password=token_urlsafe(24),
                    display_name=self.marker, role=role)

    def register(self, data):
        return self.send("/auth/register", method="POST", data=data)

    def login(self, data):
        return self.send("/auth/login", method="POST", data={k: data[k] for k in ("email", "password")})

    def token(self, data):
        status, _, body = self.login(data)
        assert status == 200 and set(body) == {"accessToken"}
        return body["accessToken"]

    def account(self, label, role="guest"):
        data = self.data(label, role)
        status, _, user = self.register(data)
        assert status == 201
        return user, self.token(data)


@pytest.fixture
def scenario(test_env):
    if os.environ.get("TEST_DB_NAME") != "stayrent_test" or "LAB09_HTTP_PORT" not in os.environ:
        pytest.skip("Укажите отдельную stayrent_test и LAB09_HTTP_PORT")
    env = test_env
    base = f"http://127.0.0.1:{int(os.environ['LAB09_HTTP_PORT'])}/api/v1"
    with urlopen(base + "/health", timeout=5) as response:
        assert json.load(response)["environment"] == "test"
    with connect(host="127.0.0.1", port=env["DB_HOST_PORT"], user=env["DB_USER"],
                 password=env["DB_PASSWORD"], dbname="stayrent_test", autocommit=True) as db:
        assert db.execute("SELECT current_database()").fetchone() == ("stayrent_test",)
        case = Scenario(base, db)
        try:
            yield case
        finally:
            users = (case.marker + "-%",)
            db.execute("DELETE FROM bookings WHERE guest_id IN (SELECT id FROM users WHERE email LIKE %s)", users)
            db.execute("DELETE FROM properties WHERE host_id IN (SELECT id FROM users WHERE email LIKE %s)", users)
            db.execute("DELETE FROM property_types WHERE name = %s", (case.marker,))
            db.execute("DELETE FROM users WHERE email LIKE %s", users)


def test_p1_registration(scenario):
    data = scenario.data("register")
    data["email"] = data["email"].upper()
    status, _, body = scenario.register(data)
    assert status == 201 and set(body) == {"id", "email", "display_name", "role"}
    assert body["email"] == data["email"].lower()
    [hash_value] = scenario.db.execute("SELECT password_hash FROM users WHERE id = %s", (body["id"],)).fetchone()
    assert hash_value.startswith("$argon2id$") and PasswordHasher().verify(hash_value, data["password"])
    print("P1: HTTP 201, normalized email, public response, Argon2id hash only in PostgreSQL")


def test_p2_duplicate(scenario):
    data = scenario.data("duplicate")
    assert scenario.register(data)[0] == 201
    scenario.verify_error("P2", scenario.register(data | {"email": data["email"].upper()}), 409, "CONFLICT")


def test_p3_wrong_password(scenario):
    data = scenario.data("wrong")
    assert scenario.register(data)[0] == 201
    wrong = scenario.login(data | {"password": token_urlsafe(24)})
    first = scenario.verify_error("P3", wrong, 401, "UNAUTHORIZED")
    missing = scenario.login(data | {"email": scenario.marker + "-missing@example.com"})
    second = scenario.verify_error("P3 unknown email", missing, 401, "UNAUTHORIZED")
    assert first["message"] == second["message"]


def test_p4_login(scenario):
    data = scenario.data("login")
    assert scenario.register(data)[0] == 201
    assert scenario.token(data)
    print("P4: HTTP 200, accessToken present")


def test_p5_no_token(scenario):
    scenario.verify_error("P5", scenario.send("/bookings/1"), 401, "UNAUTHORIZED")


def test_p6_damaged_token(scenario):
    _, token = scenario.account("damaged")
    header, payload, signature = token.split(".")
    first = "A" if signature[0] != "A" else "B"
    invalid = ".".join((header, payload, first + signature[1:]))
    scenario.verify_error("P6", scenario.send("/bookings/1", token=invalid), 401, "UNAUTHORIZED")


def test_p7_guest_admin_route(scenario):
    _, token = scenario.account("ordinary")
    scenario.verify_error("P7", scenario.send("/property-types", method="POST", data={"name": scenario.marker}, token=token),
                          403, "FORBIDDEN")


def test_p8_admin_creates_type(scenario):
    admin = scenario.data("admin")
    scenario.db.execute(
        "INSERT INTO users (email, password_hash, display_name, role) VALUES (%s, %s, %s, %s)",
        (admin["email"], PasswordHasher().hash(admin["password"]), admin["display_name"], "admin"),
    )
    status, _, body = scenario.send("/property-types", method="POST", data={"name": scenario.marker},
                                    token=scenario.token(admin))
    assert status == 201 and set(body) == {"id", "name"} and body["name"] == scenario.marker
    print("P8: HTTP 201, admin created a property type")


def test_p9_foreign_booking(scenario):
    _, host = scenario.account("host", "host")
    _, guest = scenario.account("guest")
    _, visitor = scenario.account("visitor")
    [type_id] = scenario.db.execute("INSERT INTO property_types (name) VALUES (%s) RETURNING id", (scenario.marker,)).fetchone()
    status, _, prop = scenario.send("/properties", method="POST", token=host, data=dict(
        property_type_id=type_id, title=scenario.marker, city="Москва", address="Учебный адрес",
        max_guests=2, base_nightly_price=3000, weekend_markup_percent=20, is_active=True,
    ))
    assert status == 201
    start = datetime.now(ZoneInfo("Europe/Moscow")).date() + timedelta(days=2)
    status, _, booking = scenario.send("/bookings", method="POST", token=guest, data=dict(
        property_id=prop["id"], check_in=start.isoformat(), check_out=(start + timedelta(days=2)).isoformat(), guest_count=1,
    ))
    assert status == 201
    scenario.verify_error("P9", scenario.send(f"/bookings/{booking['id']}", token=visitor), 403, "FORBIDDEN")
    assert scenario.send(f"/bookings/{booking['id']}", token=guest)[0] == 200
