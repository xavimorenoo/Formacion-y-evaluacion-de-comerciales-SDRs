"""Application failures independent of transport and infrastructure."""


class AuthenticationRequired(Exception):
    pass


class AccessDenied(Exception):
    pass


class ResourceNotFound(Exception):
    pass


class Conflict(Exception):
    pass


class InvalidInput(Exception):
    pass


class DependencyUnavailable(Exception):
    pass


class RateLimitExceeded(Exception):
    def __init__(self, retry_after: int) -> None:
        super().__init__(
            "Has alcanzado el límite temporal. Espera un momento y vuelve a intentarlo."
        )
        self.retry_after = retry_after
