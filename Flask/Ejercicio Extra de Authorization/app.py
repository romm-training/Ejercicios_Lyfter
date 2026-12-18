import os, logging, sys
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import text
from flask import Flask, jsonify
from functools import partial

from infrastructure.db import Base, create_db_engine, create_session_factory
from infrastructure.password_hasher import WerkzeugPasswordHasher
from infrastructure.jwt_provider import JwtSigner, JwtVerifier
from exceptions import ConfigurationError, ValidationError
from token_type import TokenType
from repositories.unit_of_work import UnitOfWork

from services.user_service import UserService
from services.contact_service import ContactService
from services.authentication_service import AuthenticationService

from routes.error_handlers import register_error_handlers
from routes.decorators import AuthenticationGuard
from routes.user_routes import register_user_routes
from routes.contact_routes import register_contact_routes
from routes.authentication_routes import register_authentication_routes

logger = logging.getLogger(__name__)
def configure_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s"
    )

def get_database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("Variable no configurada en las variables de entorno.")
    return url

BASE_DIR = Path(__file__).resolve().parent
JWT_ISSUER = "contact-app"
JWT_AUDIENCE = "contact-app-customers"

def get_int_env(name: str, default: int) -> int:
    env_value = os.getenv(name)
    if env_value == None:
        return default

    try:
        value = int(env_value)
    except ValueError as e:
        raise ConfigurationError(f"Error al cargar variable '{name}'.")

    if value <= 0:
        raise ConfigurationError(f"El valor de '{name}' debe ser mayor que 0.")

    return value

def read_key(name: str) -> str:
    key_path = os.getenv(name)

    if key_path == None:
        raise ConfigurationError(f"La variable '{name}' no se encuentra.")

    return (BASE_DIR / key_path).read_text()

if __name__ == ("__main__"):
    load_dotenv()
    configure_logging()
    engine=None

    try:
        hasher = WerkzeugPasswordHasher()
        private_key = read_key("JWT_PRIVATE_KEY_PATH")
        public_key = read_key("JWT_PUBLIC_KEY_PATH")
        access_signer = JwtSigner(
            private_key, 
            JWT_ISSUER, 
            JWT_AUDIENCE, 
            TokenType.ACCESS,
            timedelta(minutes=get_int_env("ACCESS_TOKEN_EXPIRES_MINUTES", 15))
            )
        refresh_signer = JwtSigner(
            private_key, 
            JWT_ISSUER,
            JWT_AUDIENCE,
            TokenType.REFRESH,
            timedelta(days=get_int_env("REFRESH_TOKEN_EXPIRES_DAYS", 7))
            )
        access_verifier = JwtVerifier(
            public_key, 
            JWT_ISSUER, 
            JWT_AUDIENCE, 
            TokenType.ACCESS
            )
        refresh_verifier = JwtVerifier(
            public_key,
            JWT_ISSUER,
            JWT_AUDIENCE,
            TokenType.REFRESH
            )

        engine = create_db_engine(os.getenv("DATABASE_URL"))
        session_factory = create_session_factory(engine)
        uow_factory = partial(UnitOfWork, session_factory)

        contact_service = ContactService(uow_factory)
        user_service = UserService(uow_factory, hasher)
        authentication_service = AuthenticationService(
            uow_factory, 
            hasher, 
            access_signer, 
            refresh_signer,
            refresh_verifier
            )

        guard = AuthenticationGuard(access_verifier)

        app = Flask(__name__)

        register_error_handlers(app)
        register_user_routes(app, user_service, guard)
        register_contact_routes(app, contact_service, guard)
        register_authentication_routes(app, authentication_service, guard)

    except ValidationError as ve:
        logger.error(f"Datos invalidos: {ve}")

    logging.basicConfig(level=logging.INFO)
    app.run(debug=True, use_reloader=False)

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200
