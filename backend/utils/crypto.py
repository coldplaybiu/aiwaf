# 文件路径: backend/utils/crypto.py
import base64
from hashlib import sha256

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from config import get_settings


def _build_key() -> bytes:
    settings = get_settings()
    return sha256(settings.aes_key.encode("utf-8")).digest()


def encrypt_text(plain_text: str) -> str:
    key = _build_key()
    iv = __import__("os").urandom(16)
    padder = padding.PKCS7(128).padder()
    padded = padder.update(plain_text.encode("utf-8")) + padder.finalize()

    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    encryptor = cipher.encryptor()
    encrypted = encryptor.update(padded) + encryptor.finalize()
    return base64.b64encode(iv + encrypted).decode("utf-8")


def decrypt_text(cipher_text: str) -> str:
    raw = base64.b64decode(cipher_text.encode("utf-8"))
    iv = raw[:16]
    encrypted = raw[16:]

    key = _build_key()
    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    decryptor = cipher.decryptor()
    padded = decryptor.update(encrypted) + decryptor.finalize()

    unpadder = padding.PKCS7(128).unpadder()
    plain = unpadder.update(padded) + unpadder.finalize()
    return plain.decode("utf-8")
