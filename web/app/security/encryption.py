from cryptography.fernet import Fernet
from flask import current_app


def get_cipher() -> Fernet:

    key = current_app.config["MFA_ENCRYPTION_KEY"]

    return Fernet(key.encode("ascii"))


def encrypt_secret(secret: str) -> str:

    cipher = get_cipher()

    return cipher.encrypt(
        secret.encode("utf-8")
    ).decode("ascii")


def decrypt_secret(encrypted_secret: str) -> str:

    cipher = get_cipher()

    return cipher.decrypt(
        encrypted_secret.encode("ascii")
    ).decode("utf-8")