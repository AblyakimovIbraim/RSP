"""Общий вход через реальный HTTP API для интеграционных фикстур."""

import json
import os
from urllib.request import Request, urlopen

from dotenv import dotenv_values
import pytest


@pytest.fixture(scope="session")
def test_env():
    return dotenv_values(os.environ.get("TEST_ENV_FILE", ".env"))


@pytest.fixture(scope="session")
def jwt_login():
    def login(base: str, email: str, password: str) -> str:
        request = Request(
            base + "/auth/login",
            data=json.dumps({"email": email, "password": password}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=8) as response:
            assert response.status == 200
            return json.load(response)["accessToken"]
    return login
