class AppError(Exception):
    status_code = 500
    message = "Error interno de la aplicación."

class NotFoundError(AppError):
    status_code = 404
    message = "No se encontró el recurso."

class ConflictError(AppError):
    status_code = 409
    message = "El recurso ya existe."

class ValidationError(AppError):
    status_code = 422
    message = "Error en validación de datos."

class AuthenticationError(AppError):
    status_code = 401
    message = "Error de autenticación."

class AuthorizationError(AppError):
    status_code = 403
    message = "Error de autorización al recurso solicitado."

class ConfigurationError(AppError):
    status_code = 500
    message = "Error de configuración."

class InvalidTokenError(AppError):
    status_code = 401
    message = "Token inválido."

class InvalidCredentialsError(AuthenticationError):
    message = "Credenciales inválidas."