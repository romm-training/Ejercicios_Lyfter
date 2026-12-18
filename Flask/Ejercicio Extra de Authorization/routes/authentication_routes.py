from flask import Flask, jsonify, request

from dtos.user_dto import UserLoginDTO
from dtos.auth_dto import RefreshTokenDTO
from roles import Role
from routes.decorators import AuthenticationGuard
from services.authentication_service import AuthenticationService

_BASE_URL = "/api/v1"

def register_authentication_routes(
    app: Flask, service: AuthenticationService, guard: AuthenticationGuard
) -> None:
    @app.route(_BASE_URL + "/login", methods=["POST"])
    def login():
        req = request.get_json()
        data = UserLoginDTO.model_validate(req)
        ip = request.remote_addr or "0.0.0.0"
        tokens = service.login(data, ip)
        return jsonify(tokens.model_dump(mode="json")), 200

    @app.route(_BASE_URL + "/login-history/<int:user_id>", methods=["GET"])
    @guard.require_role(Role.ADMIN)
    def login_history(user_id: int):
        rows = service.get_login_history(user_id)
        return jsonify([r.model_dump(mode="json") for r in rows]), 200

    @app.route(_BASE_URL + "/refresh", methods=["POST"])
    def refresh():
        req = request.get_json()
        data = RefreshTokenDTO.model_validate(req)
        tokens = service.refresh(data)
        return jsonify(tokens.model_dump(mode="json")), 200

    @app.route(_BASE_URL + "/logout", methods=["POST"])
    def logout():
        req = request.get_json()
        data = RefreshTokenDTO.model_validate(req)
        service.logout(data)
        return "", 204
