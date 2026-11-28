from app.identity.application.ports import UserRepository
from app.identity.domain.models import User
from app.shared.errors import InvalidInput


class UpdateProfile:
    def __init__(self, users: UserRepository) -> None:
        self._users = users

    async def execute(self, user: User, display_name: str) -> User:
        name = display_name.strip()
        if not 1 <= len(name) <= 100:
            raise InvalidInput("El nombre debe tener entre 1 y 100 caracteres.")
        return await self._users.update_name(user, name)
