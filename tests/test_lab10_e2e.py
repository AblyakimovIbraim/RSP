"""Полный HTTP-сценарий аренды в PostgreSQL и проверка журналов."""

from datetime import datetime, timedelta
import json
import os
import re
from secrets import token_urlsafe
import subprocess
from urllib.parse import urlencode
from uuid import UUID
from zoneinfo import ZoneInfo

from test_lab09_acceptance import scenario


def test_rental_flow_and_access_log(scenario, test_env):
    requests = {}
    sensitive = [test_env["JWT_SECRET"], test_env["DB_PASSWORD"]]

    def record(result, method, path, status, user_id=None):
        actual, headers, body = result
        assert actual == status
        request_id = headers["X-Request-ID"]
        assert UUID(request_id).version == 4 and request_id not in requests
        requests[request_id] = (method, path, status, user_id)
        return headers, body

    def send(path, method="GET", status=200, token=None, data=None, user_id=None, route=None):
        response = scenario.send(path, method=method, token=token, data=data)
        return record(response, method, route or path.partition("?")[0], status, user_id)

    def account(role):
        data = scenario.data(role, role)
        sensitive.append(data["password"])
        _, user = record(scenario.register(data), "POST", "/auth/register", 201)
        assert user["role"] == role and "password" not in user and "password_hash" not in user
        _, session = record(scenario.login(data), "POST", "/auth/login", 200)
        token = session["accessToken"]
        sensitive.append(token)
        return user["id"], token

    host_id, host = account("host")
    [type_id] = scenario.db.execute(
        "INSERT INTO property_types (name) VALUES (%s) RETURNING id", (scenario.marker,),
    ).fetchone()
    address_marker = token_urlsafe(24)
    sensitive.append(address_marker)
    property_data = dict(
        property_type_id=type_id, title="Синтетическое жильё", city="Москва",
        address=address_marker, max_guests=3, base_nightly_price=3000,
        weekend_markup_percent=20, is_active=True,
    )
    headers, prop = send("/properties", "POST", 201, host, property_data, host_id)
    property_path = f"/properties/{prop['id']}"
    assert headers["Location"] == f"/api/v1{property_path}"

    [(offset,)] = scenario.db.execute(
        "SELECT count(*) FROM properties WHERE is_active AND id < %s", (prop["id"],),
    ).fetchall()
    query_marker = token_urlsafe(24)
    sensitive.append(query_marker)
    query = urlencode({"limit": 1, "offset": offset, "token": query_marker})
    assert send(f"/properties?{query}")[1] == [prop]
    assert send(property_path, route="/properties/{id}")[1] == prop

    guest_id, guest = account("guest")
    today = datetime.now(ZoneInfo("Europe/Moscow")).date()
    start = today + timedelta(days=7 + (4 - today.weekday()) % 7)
    booking_data = dict(property_id=prop["id"], check_in=start.isoformat(),
                        check_out=(start + timedelta(days=3)).isoformat(), guest_count=2)
    headers, booking = send("/bookings", "POST", 201, guest, booking_data, guest_id)
    booking_path = f"/bookings/{booking['id']}"
    assert headers["Location"] == f"/api/v1{booking_path}"
    assert booking["guest_id"] == guest_id and booking["total_price"] == 10200
    assert send(booking_path, token=guest, user_id=guest_id, route="/bookings/{id}")[1] == booking
    _, overlap = send("/bookings", "POST", 409, guest, booking_data, guest_id)
    assert overlap["error"]["code"] == "CONFLICT"
    _, cancelled = send(booking_path, "PATCH", 200, guest, {"status": "cancelled"},
                        guest_id, "/bookings/{id}")
    assert cancelled["status"] == "cancelled" and cancelled["total_price"] == booking["total_price"]
    _, free_property = send("/properties", "POST", 201, host, property_data, host_id)
    assert send(f"/properties/{free_property['id']}", "DELETE", 204,
                host, user_id=host_id, route="/properties/{id}")[1] is None

    logs = subprocess.check_output(
        ["docker", "logs", os.environ["TEST_API_CONTAINER"]], stderr=subprocess.STDOUT, text=True, encoding="utf-8",
    )
    assert all(secret not in logs for secret in sensitive)
    assert not re.search(r'INFO:\s+\S+ - "[A-Z]+ ', logs), "Дублирующий access log Uvicorn"
    events = [json.loads(line) for line in logs.splitlines() if line.startswith("{")]
    for request_id, (method, route, status, user_id) in requests.items():
        [event] = [row for row in events if row["requestId"] == request_id]
        assert (event["method"], event["path"], event["status"]) == (method, "/api/v1" + route, status)
        assert event["latency_ms"] >= 0
        assert event.get("userId") == user_id
    print(f"E2E: {len(requests)} responses matched unique JSON access records; no secret markers or duplicate Uvicorn access records")
