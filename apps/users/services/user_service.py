from __future__ import annotations

from apps.users.errors import UserNotFoundError
from apps.users.models import User
from apps.users.repositories.user_repository import UserRepository


class UserService:
    def __init__(self, repository: UserRepository | None = None):
        self.repository = repository or UserRepository()

    def get_user(self, user_id: int) -> User:
        try:
            return self.repository.get_by_id(user_id)
        except User.DoesNotExist as exc:
            raise UserNotFoundError(f"User id={user_id} not found") from exc
