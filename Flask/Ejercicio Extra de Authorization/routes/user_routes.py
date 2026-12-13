from flask import Flask, jsonify, request, g

from dtos.user_dto import UserDTO, UserCreateDTO, UserLoginDTO, UserUpdateDTO
from roles import Role
from routes.decorators import AuthenticationGuard
from services.user_service import UserService
from exceptions import AuthorizationError

_BASE_URL = "/api/v1/users"

def register_user_routes(
        app: Flask, 
        service: UserService, 
        guard: AuthenticationGuard
        ) -> None:
    @app.route(_BASE_URL, methods=["POST"])
    def create_user():
        req = request.get_json()
        data = UserCreateDTO.model_validate(req)
        user = service.create(data)
        return jsonify(user.model_dump(mode="json")), 201

    @app.route(_BASE_URL, methods=["GET"])
    @guard.require_role(Role.ADMIN)
    def get_all_users():
        users = service.get_all()
        return jsonify([u.model_dump(mode="json") for u in users]), 200

    @app.route(_BASE_URL + "/<int:user_id>", methods=["GET"])
    @guard.require_role(Role.ADMIN)
    def get_user_by_id(user_id: int):
        user = service.get_by_id(user_id)
        return jsonify(user.model_dump(mode="json")), 200

    @app.route(_BASE_URL + "/<int:user_id>", methods=["PUT"])
    @guard.require_authentication
    def update_user(user_id: int):
        is_admin = g.current_user["role"] == Role.ADMIN
        is_owner = int(g.current_user["sub"]) == user_id
        if not is_admin and not is_owner:
            raise AuthorizationError()
        
        req = request.get_json()
        data = UserUpdateDTO.model_validate(req)
        user = service.update(user_id, data)
        return jsonify(user.model_dump(mode="json")), 200

    @app.route(_BASE_URL + "/<int:user_id>", methods=["DELETE"])
    @guard.require_role(Role.ADMIN)
    def delete_user(user_id: int):
        service.delete(user_id)
        return "", 204