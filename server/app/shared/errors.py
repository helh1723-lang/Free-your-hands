from __future__ import annotations


class AppError(Exception):
    def __init__(self, message: str, code: str, status_code: int):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class ValidationAppError(AppError):
    def __init__(self, message: str):
        super().__init__(message, "VALIDATION_ERROR", 422)


class NotFoundError(AppError):
    def __init__(self, resource: str, resource_id: str):
        super().__init__(f"{resource} not found: {resource_id}", "NOT_FOUND", 404)


class FileTypeError(AppError):
    def __init__(self, message: str):
        super().__init__(message, "UNSUPPORTED_FILE_TYPE", 415)
