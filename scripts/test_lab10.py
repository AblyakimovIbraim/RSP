"""Чистый Compose-проект, полный pytest и сверка OpenAPI ЛР №10."""

import argparse
import json
import os
from pathlib import Path
from secrets import token_hex, token_urlsafe
import socket
import subprocess
import sys
import tempfile
from time import monotonic, sleep
from urllib.request import urlopen
from uuid import uuid4

from dotenv import dotenv_values
from openapi_spec_validator import validate
import yaml

ROOT = Path(__file__).resolve().parents[1]


def free_ports():
    with socket.socket() as http, socket.socket() as db:
        http.bind(("127.0.0.1", 0))
        db.bind(("127.0.0.1", 0))
        return str(http.getsockname()[1]), str(db.getsockname()[1])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-cache", action="store_true", help="Собрать образ без слоя кэша")
    parser.add_argument("--keep", action="store_true", help="Оставить учебный стек для снимков экрана")
    args = parser.parse_args()
    project = f"stayrent-lab10-{uuid4().hex[:8]}"
    http_port, db_port = free_ports()
    directory = Path(tempfile.mkdtemp(prefix="stayrent-lab10-", dir=ROOT / ".venv"))
    env_file = directory / "compose.env"
    values = dotenv_values(ROOT / ".env.example")
    values.update(
        APP_ENV="test", DB_NAME="stayrent_test", DB_HOST="127.0.0.1", DB_HOST_PORT=db_port,
        DB_PORT=db_port, HTTP_PORT=http_port, DB_PASSWORD=token_hex(24), JWT_SECRET=token_urlsafe(48),
    )
    env_file.write_text("".join(f"{key}={value}\n" for key, value in values.items()), encoding="utf-8")
    env = os.environ | values | {
        "TEST_ENV_FILE": str(env_file), "TEST_DB_NAME": "stayrent_test", "TEST_DB_PORT": db_port,
        "LAB07_HTTP_PORT": http_port, "LAB08_HTTP_PORT": http_port, "LAB09_HTTP_PORT": http_port,
        "LAB08_STOP_DB": "1", "PYTHONIOENCODING": "utf-8",
    }
    env.pop("COMPOSE_FILE", None)
    compose = ["docker", "compose", "-f", "docker-compose.yml", "--env-file", str(env_file), "-p", project]

    def run(*command, capture=False, check=True):
        return subprocess.run(command, cwd=ROOT, env=env, text=True, encoding="utf-8",
                              check=check, stdout=subprocess.PIPE if capture else None).stdout

    base = f"http://127.0.0.1:{http_port}"

    def get(path):
        with urlopen(base + path, timeout=5) as response:
            return response.status, response.headers, json.load(response)

    started = False
    try:
        # Изоляция основана на уникальном имени и пустом собственном томе.
        existing = run("docker", "volume", "ls", "-q", "--filter",
                       f"label=com.docker.compose.project={project}", capture=True)
        if existing.strip():
            raise RuntimeError("У тестового проекта уже есть том")
        run(*compose, "config", "--quiet")
        print(f"Test project: {project}, HTTP {http_port}, PostgreSQL {db_port}", flush=True)
        started = True
        if args.no_cache:
            run(*compose, "build", "--no-cache", "app")
        run(*compose, "up", "-d", *([] if args.no_cache else ["--build"]))
        container = run(*compose, "ps", "-q", "app", capture=True).strip()
        deadline = monotonic() + 60
        while monotonic() < deadline:
            if run("docker", "inspect", "-f", "{{.State.Health.Status}}", container, capture=True).strip() == "healthy":
                break
            sleep(.5)
        else:
            raise RuntimeError("Контейнер app не достиг статуса healthy")
        db_container = run(*compose, "ps", "-q", "db", capture=True).strip()
        migrate_container = run(*compose, "ps", "-a", "-q", "migrate", capture=True).strip()
        if run("docker", "inspect", "-f", "{{.State.Health.Status}}", db_container, capture=True).strip() != "healthy":
            raise RuntimeError("Контейнер db не достиг статуса healthy")
        migrate_status = run(
            "docker", "inspect", "-f", "{{.State.Status}}/{{.State.ExitCode}}", migrate_container, capture=True,
        ).strip()
        if migrate_status != "exited/0":
            raise RuntimeError("Сервис migrate не завершился с кодом 0")
        run(*compose, "ps", "-a")
        revision = run(
            *compose, "exec", "-T", "db", "sh", "-ec",
            'psql -XAt -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT version, dirty FROM schema_migrations;"',
            capture=True,
        ).strip()
        if revision != "2|f":
            raise RuntimeError(f"Неожиданная версия схемы: {revision}")
        print("P1: fresh volume, app/db healthy, migrate exited 0, version=2 dirty=false", flush=True)
        for path in ("/api/v1/health", "/health"):
            code, headers, body = get(path)
            if code != 200 or body["status"] != "UP" or body["db"] != "UP" or not headers["X-Request-ID"]:
                raise RuntimeError(f"Проверка {path} завершилась неудачно")
            print(f"P2: {path} HTTP {code}, status=UP, db=UP", flush=True)
        env["TEST_API_CONTAINER"] = container
        run(sys.executable, "-B", "-m", "pytest", "-q", "-s", "-p", "no:cacheprovider", "tests")
        print("P5: pytest exit code 0", flush=True)

        spec = yaml.safe_load((ROOT / "openapi.yaml").read_text(encoding="utf-8"))
        runtime = get("/openapi.json")[2]
        validate(spec)
        validate(runtime)
        if any(spec[key] != runtime[key] for key in ("openapi", "paths", "components")):
            raise RuntimeError("openapi.yaml отличается от контракта приложения")
        print("P6: OpenAPI validator passed for YAML and runtime; paths and components match", flush=True)
    finally:
        if started and args.keep:
            print(f'Compose: docker compose --env-file "{env_file}" -p {project}', flush=True)
        else:
            try:
                if started:
                    run(*compose, "down")
            finally:
                env_file.unlink()
                directory.rmdir()


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode) from None
