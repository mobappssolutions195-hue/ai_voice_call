from fastapi import HTTPException, status


class TenantAccessDeniedException(HTTPException):
    def __init__(self, detail: str = "Access to this organisation is denied"):
        super().__init__(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


class TenantNotFoundException(HTTPException):
    def __init__(self, detail: str = "Organisation not found or inactive"):
        super().__init__(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


class RolePermissionDeniedException(HTTPException):
    def __init__(self, detail: str = "Insufficient permissions for this operation"):
        super().__init__(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


class AuthenticationFailedException(HTTPException):
    def __init__(self, detail: str = "Could not validate credentials"):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
            headers={"WWW-Authenticate": "Bearer"},
        )


class ResourceNotFoundException(HTTPException):
    def __init__(self, resource_name: str = "Resource"):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{resource_name} not found"
        )


class LowConfidenceEscalationException(HTTPException):
    def __init__(self, detail: str = "Knowledge base confidence is below threshold; escalating to human agent"):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=detail
        )


class ValidationErrorException(HTTPException):
    def __init__(self, detail: str = "Invalid input or validation constraint violated"):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=detail
        )

