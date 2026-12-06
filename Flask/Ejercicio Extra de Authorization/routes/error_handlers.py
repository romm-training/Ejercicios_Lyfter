import logging
from flask import Flask, jsonify
from pydantic import ValidationError
from werkzeug.exceptions import HTTPException 

from exceptions import AppError

logger = logging.getLogger(__name__)

def register_error_handlers(app: Flask) -> None:
    def handle_app_error(exc: AppError):
        return jsonify({"error": exc.message}), exc.status_code

    def handle_validation_error(exc: ValidationError):
        details = exc.errors(include_input=False, include_context=False, include_url=False)
        return jsonify({"error": "Datos inválidos", "details": details}), 400

    def handle_http_error(exc: HTTPException):
        return jsonify({"error": exc.description}), exc.code

    def handle_unexpected_error(exc: Exception):
        logger.exception("Error no controlado")
        return jsonify({"error": "Error interno"}), 500

    app.register_error_handler(AppError, handle_app_error)
    app.register_error_handler(ValidationError, handle_validation_error)
    app.register_error_handler(HTTPException, handle_http_error)
    app.register_error_handler(Exception, handle_unexpected_error)
    