"""Ошибки предметной области и слой хранения."""


class DomainError(Exception):
    """Базовая ошибка приложения."""


class ErrNotFound(DomainError):
    """Запрошенная запись отсутствует."""


class ErrAlreadyExists(DomainError):
    """Запись с таким уникальным ключом уже существует."""


class ErrConflict(DomainError):
    """Операция конфликтует с существующими данными."""


class ErrInvalidInput(DomainError):
    """Данные нарушают ограничение или входной контракт."""


class ErrStorage(DomainError):
    """Непредвиденная ошибка слоя хранения."""


class ErrForbidden(DomainError):
    """Роль или права на запись не позволяют выполнить операцию."""


class ErrUnauthorized(DomainError):
    """Учётные данные или токен не прошли проверку."""
