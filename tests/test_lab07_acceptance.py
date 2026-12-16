"""П1–П9 через HTTP, PostgreSQL и отдельный контейнер Compose."""

from dataclasses import dataclass
from datetime import datetime, timedelta
import json
import os
from secrets import token_urlsafe
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4
from zoneinfo import ZoneInfo

from argon2 import PasswordHasher
from dotenv import dotenv_values
from psycopg import connect
import pytest


@pytest.fixture
def scenario(jwt_login):
    if os.environ.get("TEST_DB_NAME") != "stayrent_test" or "LAB07_HTTP_PORT" not in os.environ:
        pytest.skip("Укажите отдельную stayrent_test и LAB07_HTTP_PORT")
    env = dotenv_values(".env")
    base = f"http://127.0.0.1:{int(os.environ['LAB07_HTTP_PORT'])}/api/v1"
    with urlopen(f"{base}/health", timeout=5) as response:
        assert json.load(response)["environment"] == "test"
    with connect(host="127.0.0.1", port=env["DB_HOST_PORT"], user=env["DB_USER"],
                 password=env["DB_PASSWORD"], dbname="stayrent_test", autocommit=True) as db:
        assert db.execute("SELECT current_database()").fetchone() == ("stayrent_test",)
        marker = f"synthetic-lab07-{uuid4().hex}"
        ids = {}
        tokens = {}
        password = token_urlsafe(24)
        password_hash = PasswordHasher().hash(password)
        try:
            for role in ("guest", "host"):
                email = f"{marker}-{role}@example.com"
                [ids[role]] = db.execute(
                    "INSERT INTO users (email, password_hash, display_name, role) VALUES (%s, %s, %s, %s) RETURNING id",
                    (email, password_hash, marker, role),
                ).fetchone()
                tokens[role] = jwt_login(base, email, password)
            [ids["type"]] = db.execute("INSERT INTO property_types (name) VALUES (%s) RETURNING id", (marker,)).fetchone()
            yield Scenario(base, db, ids, marker, tokens)
        finally:
            if "host" in ids:
                for query in (
                    "DELETE FROM bookings WHERE property_id IN (SELECT id FROM properties WHERE host_id = %s)",
                    "DELETE FROM price_overrides WHERE property_id IN (SELECT id FROM properties WHERE host_id = %s)",
                    "DELETE FROM properties WHERE host_id = %s",
                ):
                    db.execute(query, (ids["host"],))
            if "type" in ids:
                db.execute("DELETE FROM property_types WHERE id = %s", (ids["type"],))
            for role in ("guest", "host"):
                if role in ids:
                    db.execute("DELETE FROM users WHERE id = %s", (ids[role],))


@dataclass
class Scenario:
    base: str
    db: object
    ids: dict
    marker: str
    tokens: dict

    def request(self, method, path, *, role=None, data=None):
        headers = {"Content-Type": "application/json"} if data is not None else {}
        if role:
            headers["Authorization"] = "Bearer " + self.tokens[role]
        request = Request(self.base + path, method=method, headers=headers,
                          data=json.dumps(data).encode() if data is not None else None)
        try:
            response = urlopen(request, timeout=8)
        except HTTPError as error:
            response = error
        with response:
            raw = response.read()
            if response.status >= 400:
                error = json.loads(raw)["error"]
                assert {"code", "message", "timestamp", "requestId"} <= error.keys()
                assert error["requestId"] == response.headers["X-Request-ID"]
            return response.status, response.headers, json.loads(raw) if raw else None

    def property_data(self):
        return dict(property_type_id=self.ids["type"], title=self.marker, city="Москва",
                    address="Учебный адрес", max_guests=2, base_nightly_price=3000,
                    weekend_markup_percent=20, is_active=True)

    def property(self):
        status, headers, body = self.request("POST", "/properties", role="host", data=self.property_data())
        assert status == 201 and headers["Location"] == f"/api/v1/properties/{body['id']}"
        return body["id"]

    def booking_data(self, property_id):
        today = datetime.now(ZoneInfo("Europe/Moscow")).date()
        start = today + timedelta(days=7 + (4 - today.weekday()) % 7)
        return dict(property_id=property_id, check_in=start.isoformat(),
                    check_out=(start + timedelta(days=3)).isoformat(), guest_count=2)

    def booking(self, data):
        return self.request("POST", "/bookings", role="guest", data=data)


def test_p1_property_create_location(scenario):
    assert scenario.property() > 0


def test_p2_property_limit(scenario):
    for _ in range(3):
        scenario.property()
    status, _, values = scenario.request("GET", "/properties?limit=2")
    assert status == 200 and len(values) == 2


def test_p3_property_put(scenario):
    path = f"/properties/{scenario.property()}"
    updated = scenario.property_data() | {"title": "Синтетическое изменение"}
    status, _, body = scenario.request("PUT", path, role="host", data=updated)
    assert status == 200 and body["title"] == updated["title"]
    assert scenario.request("GET", path)[2]["title"] == updated["title"]


def test_p4_missing_property(scenario):
    [(next_id,)] = scenario.db.execute("SELECT COALESCE(max(id), 0) + 1 FROM properties").fetchall()
    assert scenario.request("GET", f"/properties/{next_id}")[0] == 404


def test_p5_booking_created(scenario):
    property_id = scenario.property()
    data = scenario.booking_data(property_id)
    scenario.db.execute(
        "INSERT INTO price_overrides (property_id, stay_date, nightly_price) VALUES (%s, %s::date + 1, %s)",
        (property_id, data["check_in"], 4200),
    )
    status, headers, body = scenario.booking(data)
    assert status == 201 and headers["Location"] == f"/api/v1/bookings/{body['id']}"
    assert body["status"] == "pending" and body["total_price"] == 10800
    scenario.db.execute(
        "UPDATE price_overrides SET nightly_price = %s WHERE property_id = %s", (4500, property_id),
    )
    status, _, result = scenario.request("GET", f"/bookings/{body['id']}", role="guest")
    assert status == 200 and result["total_price"] == 10800


def test_p6_past_dates(scenario):
    data = scenario.booking_data(scenario.property())
    data["check_in"] = (datetime.now(ZoneInfo("Europe/Moscow")).date() - timedelta(days=1)).isoformat()
    assert scenario.booking(data)[0] == 400


def test_p7_overlap(scenario):
    data = scenario.booking_data(scenario.property())
    assert scenario.booking(data)[0] == 201
    assert scenario.booking(data)[0] == 409


def test_p8_cancel_twice(scenario):
    status, _, booking = scenario.booking(scenario.booking_data(scenario.property()))
    assert status == 201
    path = f"/bookings/{booking['id']}"
    request = {"status": "cancelled"}
    status, _, result = scenario.request("PATCH", path, role="guest", data=request)
    assert status == 200 and result["status"] == "cancelled"
    assert scenario.request("PATCH", path, role="guest", data=request)[0] == 409


def test_p9_delete_empty_property(scenario):
    path = f"/properties/{scenario.property()}"
    status, _, body = scenario.request("DELETE", path, role="host")
    assert status == 204 and body is None
    assert scenario.request("GET", path)[0] == 404
