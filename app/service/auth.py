"""Хэширование паролей, выпуск и проверка токенов доступа."""

from datetime import datetime, timezone
from secrets import token_urlsafe
from typing import Literal

from anyio import CapacityLimiter, to_thread
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from email_validator import EmailNotValidError, validate_email
import jwt

from app.domain.errors import ErrInvalidInput, ErrNotFound, ErrUnauthorized
from app.domain.models import NewUser, User
from app.repository.interfaces import UserRepository


class AuthService:
    def __init__(self, users: UserRepository, secret: str, ttl: int) -> None:
        self.users = users
        self.secret = secret
        self.ttl = ttl
        self.hasher = PasswordHasher()
        self.password_jobs = CapacityLimiter(4)
        self.dummy_hash = self.hasher.hash(token_urlsafe(32))

    async def register(self, email: str, password: str, display_name: str, role: Literal["guest", "host"]) -> User:
        if role not in ("guest", "host"):
            raise ErrInvalidInput("Недопустимая роль при регистрации")
        password_hash = await to_thread.run_sync(self.hasher.hash, password, limiter=self.password_jobs)
        # UNIQUE в PostgreSQL проверяет уникальность и при одновременных запросах.
        return await self.users.create(NewUser(
            email=email.strip().lower(), password_hash=password_hash, display_name=display_name, role=role,
        ))

    async def login(self, email: str, password: str) -> str:
        try:
            address = validate_email(email.strip(), check_deliverability=False).normalized
            user = await self.users.get_by_email(address.lower())
        except (ErrNotFound, EmailNotValidError):
            user = None
        password_hash = user.password_hash if user is not None else self.dummy_hash
        try:
            await to_thread.run_sync(self.hasher.verify, password_hash, password, limiter=self.password_jobs)
        except (InvalidHashError, VerificationError):
            raise ErrUnauthorized("Неверный email или пароль") from None
        if user is None:
            raise ErrUnauthorized("Неверный email или пароль")
        return self.issue_token(user)

    def issue_token(self, user: User) -> str:
        issued = int(datetime.now(timezone.utc).timestamp())
        return jwt.encode(
            {"sub": str(user.id), "role": user.role, "iat": issued, "exp": issued + self.ttl},
            self.secret, algorithm="HS256",
        )

    async def authenticate(self, token: str) -> User:
        try:
            claims = jwt.decode(
                token, self.secret, algorithms=["HS256"],
                options={"require": ["sub", "role", "iat", "exp"]},
            )
            subject = claims["sub"]
            if (not isinstance(subject, str) or not subject.isascii() or not subject.isdecimal()
                    or len(subject) > 19 or not 1 <= int(subject) <= 2**63 - 1
                    or claims["role"] not in ("guest", "host", "admin")
                    or type(claims["iat"]) is not int or type(claims["exp"]) is not int
                    or claims["exp"] <= claims["iat"]):
                raise jwt.InvalidTokenError()
        except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError):
            raise ErrUnauthorized("Требуется действительный токен доступа") from None
        try:
            user = await self.users.get_by_id(int(subject))
        except ErrNotFound:
            raise ErrUnauthorized("Требуется действительный токен доступа") from None
        if user.role != claims["role"]:
            raise ErrUnauthorized("Требуется действительный токен доступа")
        return user
