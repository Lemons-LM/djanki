"""Domain exceptions for user and block operations."""

from apps.core.exceptions import DomainError


class UserNotFound(DomainError):
    """The requested user does not exist."""

    code = "user_not_found"
    http_status = 404
    default_message = "User not found"


class BotCredentialNotFound(DomainError):
    """The requested bot credential does not exist."""

    code = "bot_credential_not_found"
    http_status = 404
    default_message = "Bot credential not found"


class InvalidBlock(DomainError):
    """A block request is invalid."""

    code = "invalid_block"
    http_status = 400
    default_message = "Invalid block"


class InvalidRegistration(DomainError):
    """A self-service registration request cannot be satisfied."""

    code = "invalid_registration"
    http_status = 400
    default_message = "Registration is not available"
