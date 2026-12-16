"""П1–П9 на учебном API. П9 требует явного разрешения на остановку db."""

from datetime import datetime, timedelta
import json
import os
from secrets import token_urlsafe
import subprocess
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from argon2 import PasswordHasher
from psycopg import connect
import pytest


class Scenario:
    def __init__(self, base: str) -> None:
        self.base = base
        self.ids = {}
        self.tokens = {}

    def send(self, path, *, data=None, method="GET", raw=None, actor="host"):
        headers = {}
        if actor is not None:
            headers["Authorization"] = "Bearer " + self.tokens[actor]
        if data is not None or raw is not None:
            headers["Content-Type"] = "application/json"
        body = json.dumps(data).encode() if data is not None else raw
        try:
            response = urlopen(Request(self.base + path, method=method, headers=headers, data=body), timeout=7)
        except HTTPError as error:
            response = error
        with response:
            identifier = response.headers["X-Request-ID"]
            assert UUID(identifier).version == 4
            return response.status, identifier, json.load(response)

    def verify(self, label, result, status, code, fields=None):
        actual, identifier, body = result
        assert actual == status
        error = body["error"]
        assert error["code"] == code and error["requestId"] == identifier
        if fields is not None:
            assert {d["field"] for d in error["details"]} == fields
        print(f"{label}: HTTP {status} {json.dumps(body, ensure_ascii=False)}")
        return error

    def property_data(self):
        return dict(property_type_id=self.ids["type"], title="Синтетическое жильё", city="Москва",
                    address="Учебный адрес", max_guests=2, base_nightly_price=3000,
                    weekend_markup_percent=20, is_active=True)

    def booking(self, start, end):
        return dict(property_id=self.ids["property"], check_in=start.isoformat(),
                    check_out=end.isoformat(), guest_count=1)


@pytest.fixture(scope="module")
def scenario(jwt_login, test_env):
    if os.environ.get("TEST_DB_NAME") != "stayrent_test" or "LAB08_HTTP_PORT" not in os.environ:
        pytest.skip("Укажите отдельную stayrent_test и LAB08_HTTP_PORT")
    env = test_env
    config = dict(host="127.0.0.1", port=env["DB_HOST_PORT"], user=env["DB_USER"],
                  password=env["DB_PASSWORD"], dbname="stayrent_test", autocommit=True)
    test = Scenario(f"http://127.0.0.1:{int(os.environ['LAB08_HTTP_PORT'])}/api/v1")
    assert test.send("/health", actor=None)[2]["environment"] == "test"
    marker = f"synthetic-lab08-{uuid4().hex}"
    password = token_urlsafe(24)
    password_hash = PasswordHasher().hash(password)
    try:
        with connect(**config) as db:
            assert db.execute("SELECT current_database()").fetchone() == ("stayrent_test",)
            for role in ("guest", "host"):
                email = f"{marker}-{role}@example.com"
                [test.ids[role]] = db.execute(
                    "INSERT INTO users (email, password_hash, display_name, role) VALUES (%s, %s, %s, %s) RETURNING id",
                    (email, password_hash, marker, role),
                ).fetchone()
                test.tokens[role] = jwt_login(test.base, email, password)
            [test.ids["type"]] = db.execute("INSERT INTO property_types (name) VALUES (%s) RETURNING id", (marker,)).fetchone()
        status, _, body = test.send("/properties", method="POST", data=test.property_data())
        assert status == 201
        test.ids["property"] = body["id"]
        yield test
    finally:
        if test.ids:
            with connect(**config) as db:
                if "host" in test.ids:
                    db.execute("DELETE FROM properties WHERE host_id = %s", (test.ids["host"],))
                if "type" in test.ids:
                    db.execute("DELETE FROM property_types WHERE id = %s", (test.ids["type"],))
                for role in ("guest", "host"):
                    if role in test.ids:
                        db.execute("DELETE FROM users WHERE id = %s", (test.ids[role],))


def test_p1_multiple_fields(scenario):
    data = scenario.property_data() | {"title": "", "base_nightly_price": 0, "max_guests": 0}
    scenario.verify("P1", scenario.send("/properties", method="POST", data=data),
                    400, "VALIDATION_ERROR", {"title", "base_nightly_price", "max_guests"})


def test_p2_date_order(scenario):
    today = datetime.now(ZoneInfo("Europe/Moscow")).date()
    data = scenario.booking(today + timedelta(days=2), today + timedelta(days=1))
    scenario.verify("P2", scenario.send("/bookings", method="POST", data=data, actor="guest"),
                    400, "VALIDATION_ERROR", {"check_out"})


def test_p3_unknown_field(scenario):
    scenario.verify("P3", scenario.send("/properties", method="POST", data=scenario.property_data() | {"role": "host"}),
                    400, "MALFORMED_JSON", {"role"})


def test_p4_broken_json(scenario):
    scenario.verify("P4", scenario.send("/properties", method="POST", raw=b'{"title":'),
                    400, "MALFORMED_JSON", {"body"})


def test_p5_limit(scenario):
    scenario.verify("P5", scenario.send("/properties?limit=1000"), 400, "VALIDATION_ERROR", {"limit"})


def test_p6_path_id(scenario):
    scenario.verify("P6", scenario.send("/properties/abc"), 400, "VALIDATION_ERROR", {"id"})


def test_p7_past_date(scenario):
    today = datetime.now(ZoneInfo("Europe/Moscow")).date()
    data = scenario.booking(today - timedelta(days=2), today - timedelta(days=1))
    scenario.verify("P7", scenario.send("/bookings", method="POST", data=data, actor="guest"), 400, "INVALID_INPUT")


def test_p8_not_found(scenario):
    scenario.verify("P8", scenario.send("/properties/9223372036854775807"), 404, "NOT_FOUND")


def test_p9_database_outage(scenario, test_env):
    if os.environ.get("LAB08_STOP_DB") != "1":
        pytest.skip("П9 останавливает PostgreSQL. Для учебного проекта задайте LAB08_STOP_DB=1.")

    def docker(*args):
        return subprocess.check_output(["docker", *args], stderr=subprocess.STDOUT, text=True, encoding="utf-8").strip()

    container = os.environ.get("TEST_API_CONTAINER", "stayrent-lab08-acceptance")
    assert docker("inspect", "-f", '{{ index .Config.Labels "com.docker.compose.service" }}', container) == "app"
    project = docker("inspect", "-f", '{{ index .Config.Labels "com.docker.compose.project" }}', container)
    compose = ("compose", "-p", project)
    db = docker(*compose, "ps", "-q", "db")
    assert db and docker("inspect", "-f", "{{.State.Health.Status}}", db) == "healthy"
    try:
        docker(*compose, "stop", "db")
        assert docker("inspect", "-f", "{{.State.Status}}", db) == "exited"
        status, _, body = scenario.send("/health", actor=None)
        assert status == 503 and body["status"] == body["db"] == "DOWN"
        print("Health outage: HTTP 503, status=DOWN, db=DOWN")
        error = scenario.verify("P9", scenario.send(f"/properties/{scenario.ids['property']}", actor=None),
                                500, "INTERNAL_ERROR")
        assert error["message"] == "internal server error" and "details" not in error
        logs = docker("logs", "--tail", "100", container)
        records = [json.loads(line) for line in logs.splitlines() if line.startswith("{")]
        [record] = [row for row in records if row["requestId"] == error["requestId"]]
        assert record["status"] == 500 and record["code"] == "INTERNAL_ERROR"
        assert "Traceback" in record["trace"]
        assert test_env["DB_PASSWORD"] not in logs and test_env["JWT_SECRET"] not in logs
        print("P9 log:", {key: value for key, value in record.items() if key != "trace"})
    finally:
        docker(*compose, "start", "db")
        deadline = monotonic() + 40
        while monotonic() < deadline:
            try:
                status, _, body = scenario.send("/health", actor=None)
                if status == 200 and body["status"] == body["db"] == "UP":
                    print("Health recovery: HTTP 200, status=UP, db=UP")
                    break
            except (OSError, URLError):
                pass
            sleep(.4)
        else:
            pytest.fail("Health-check не восстановился после запуска PostgreSQL")
