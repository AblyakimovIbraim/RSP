"""Бизнес-операции с объектами недвижимости."""

from app.domain.errors import ErrForbidden, ErrInvalidInput, ErrNotFound
from app.domain.models import NewProperty, Property, PropertyType, User
from app.repository.interfaces import PropertyRepository, Transaction


class PropertyService:
    def __init__(self, repository: PropertyRepository, transaction: Transaction) -> None:
        self.repository = repository
        self.transaction = transaction

    async def get(self, property_id: int) -> Property:
        prop = await self.repository.get_by_id(property_id)
        if not prop.is_active:
            raise ErrNotFound("Объект не найден")
        return prop

    async def list(self, limit: int, offset: int) -> list[Property]:
        if not 1 <= limit <= 100 or not 0 <= offset <= 2**63 - 1:
            raise ErrInvalidInput("Недопустимые параметры страницы")
        return await self.repository.list_active(limit, offset)

    async def create(self, data: NewProperty, actor: User) -> Property:
        if actor.role != "host" or actor.id != data.host_id:
            raise ErrForbidden("Создать жильё может только его хозяин")
        async with self.transaction() as repos:
            if not await repos.properties.type_exists(data.property_type_id):
                raise ErrNotFound("Тип жилья не найден")
            return await repos.properties.create(data)

    async def replace(self, property_id: int, data: NewProperty, actor: User) -> Property:
        async with self.transaction() as repos:
            await repos.properties.lock(property_id)
            current = await repos.properties.get_by_id(property_id)
            self.check_owner(current.host_id, actor)
            if not await repos.properties.type_exists(data.property_type_id):
                raise ErrNotFound("Тип жилья не найден")
            return await repos.properties.update(property_id, data.model_copy(update={"host_id": current.host_id}))

    async def delete(self, property_id: int, actor: User) -> None:
        async with self.transaction() as repos:
            await repos.properties.lock(property_id)
            current = await repos.properties.get_by_id(property_id)
            self.check_owner(current.host_id, actor)
            await repos.properties.delete(property_id)

    @staticmethod
    def check_owner(host_id: int, actor: User) -> None:
        if actor.role != "admin" and (actor.role != "host" or actor.id != host_id):
            raise ErrForbidden("Операция доступна только хозяину объекта")

    async def create_type(self, name: str, actor: User) -> PropertyType:
        if actor.role != "admin":
            raise ErrForbidden("Создать тип жилья может только администратор")
        return await self.repository.create_type(name)
