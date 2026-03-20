class AppError(Exception):
    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class StartupConfigError(AppError):
    pass


class UpstreamAPIError(AppError):
    def __init__(self, message: str, status_code: int | None = None):
        self.status_code = status_code
        super().__init__(message)


class UpstreamTimeoutError(AppError):
    pass


class ResponseParseError(AppError):
    pass
