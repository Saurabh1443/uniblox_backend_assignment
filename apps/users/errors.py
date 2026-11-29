class UserServiceError(Exception):
    """Base error for user domain; message is safe to return to the client."""


class UserNotFoundError(UserServiceError):
    pass
