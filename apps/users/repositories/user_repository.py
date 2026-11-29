from __future__ import annotations

from apps.users.models import User


class UserRepository:
    def get_by_id(self, user_id: int) -> User:
        return User.objects.get(pk=user_id)
