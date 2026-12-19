"""
Module de sécurité : chiffrement/déchiffrement des credentials
Utilise Fernet (AES-128-CBC + HMAC) pour chiffrer les mots de passe FTP
"""
import base64
import hashlib
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from pathlib import Path
import os

from core.config import settings


# Fichier pour stocker le sel (généré une fois)
SALT_FILE = settings.data_dir / ".salt"


def _get_or_create_salt() -> bytes:
    """Récupère ou crée le sel pour la dérivation de clé"""
    if SALT_FILE.exists():
        return SALT_FILE.read_bytes()
    else:
        salt = os.urandom(16)
        SALT_FILE.write_bytes(salt)
        # Rendre le fichier caché sous Windows
        try:
            import ctypes
            ctypes.windll.kernel32.SetFileAttributesW(str(SALT_FILE), 2)
        except:
            pass
        return salt


def _get_fernet() -> Fernet:
    """Crée une instance Fernet à partir de la clé de chiffrement"""
    salt = _get_or_create_salt()

    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=480000,  # OWASP recommandation 2023
    )

    key = base64.urlsafe_b64encode(
        kdf.derive(settings.encryption_key.encode())
    )
    return Fernet(key)


def encrypt_credential(plain_text: str) -> str:
    """Chiffre un credential (mot de passe) et retourne en base64"""
    f = _get_fernet()
    encrypted = f.encrypt(plain_text.encode())
    return base64.urlsafe_b64encode(encrypted).decode()


def decrypt_credential(encrypted_text: str) -> str:
    """Déchiffre un credential"""
    f = _get_fernet()
    try:
        encrypted = base64.urlsafe_b64decode(encrypted_text.encode())
        return f.decrypt(encrypted).decode()
    except (InvalidToken, Exception) as e:
        raise ValueError(f"Failed to decrypt credential: {e}")


def hash_password(password: str) -> str:
    """Hash un mot de passe (pour authentification web optionnelle)"""
    salt = os.urandom(32)
    key = hashlib.pbkdf2_hmac(
        'sha256',
        password.encode(),
        salt,
        100000
    )
    return base64.b64encode(salt + key).decode()


def verify_password(password: str, hashed: str) -> bool:
    """Vérifie un mot de passe contre son hash"""
    try:
        data = base64.b64decode(hashed.encode())
        salt = data[:32]
        key = data[32:]
        new_key = hashlib.pbkdf2_hmac(
            'sha256',
            password.encode(),
            salt,
            100000
        )
        return key == new_key
    except:
        return False
