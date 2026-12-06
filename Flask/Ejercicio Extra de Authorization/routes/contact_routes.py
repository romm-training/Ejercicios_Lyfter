from flask import Flask, jsonify, request, g

from dtos.contact_dto import ContactDTO, ContactCreateDTO, ContactUpdateDTO
from roles import Role
from routes.decorators import AuthenticationGuard
from services.contact_service import ContactService
from exceptions import AuthorizationError

_BASE_URL = "/api/v1/contacts"

def register_contact_routes(
        app: Flask, 
        service: ContactService, 
        guard: AuthenticationGuard
        ) -> None:
    @app.route(_BASE_URL, methods=["POST"])
    @guard.require_authentication
    def create_contact():
        req = request.get_json()
        data = ContactCreateDTO.model_validate(req)
        contact = service.create(
            int(g.current_user["sub"]),
            data
            )
        return jsonify(contact.model_dump(mode="json")), 201

    @app.route(_BASE_URL, methods=["GET"])
    @guard.require_authentication
    def get_all_contacts():
        if g.current_user["role"] == Role.ADMIN:
            contacts = service.get_all()
        else:
            contacts = service.get_all_by_user_id(
                int(g.current_user["sub"])
            )
        return jsonify([c.model_dump(mode="json") for c in contacts])

    @app.route(_BASE_URL + "/<int:contact_id>", methods=["GET"])
    @guard.require_authentication
    def get_contact_by_id(contact_id: int) -> ContactDTO:
        if g.current_user["role"] == Role.ADMIN:
            user_id = None
        else:
            user_id = int(g.current_user["sub"])

        contact = service.get_by_id(contact_id, user_id)
        return jsonify(contact.model_dump(mode="json")), 200

    @app.route(_BASE_URL + "/<int:contact_id>", methods=["PUT"])
    @guard.require_authentication
    def update_contact(contact_id: int) -> ContactDTO:
        if g.current_user["role"] == Role.ADMIN:
            user_id = None
        else:
            user_id = int(g.current_user["sub"])

        if user_id is not None:
            contact = service.get_by_id(contact_id)
            if contact.user_id != user_id:
                raise AuthorizationError()

        req = request.get_json()
        data = ContactUpdateDTO.model_validate(req)
        contact = service.update(contact_id, data)
        return jsonify(contact.model_dump(mode="json")), 200

    @app.route(_BASE_URL + "/<int:contact_id>", methods=["DELETE"])
    @guard.require_role(Role.ADMIN)
    def delete_contact(contact_id: int) -> None:
        if g.current_user["role"] == Role.ADMIN:
            service.delete(contact_id, None)
        else:
            service.delete(contact_id, int(g.current_user["sub"]))
        return "", 204


    

