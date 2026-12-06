from werkzeug.security import generate_password_hash, check_password_hash

class WerkzeugPasswordHasher():
    def hash(self, password: str) -> str:
        return generate_password_hash(password, method="scrypt")

    def verify(self, password: str, hashed: str) -> bool:
        return check_password_hash(hashed, password)
