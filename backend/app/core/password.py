"""密码哈希原语：Argon2id（依据 03 §3）。"""

from __future__ import annotations

from functools import lru_cache

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import get_settings

TOKEN_TYPE_ACCESS = "access"
TOKEN_TYPE_REFRESH = "refresh"

MIN_PASSWORD_LENGTH = 8
COMMON_WEAK_PASSWORDS = {
    "12345678",
    "123456789",
    "1234567890",
    "password",
    "password1",
    "password123",
    "qwerty123",
    "11111111",
    "88888888",
    "admin123",
    "admin1234",
    "letmein1",
    "iloveyou",
    "abc12345",
}


@lru_cache(maxsize=1)
def _password_hasher() -> PasswordHasher:
    settings = get_settings()
    return PasswordHasher(
        time_cost=settings.argon2_time_cost,
        memory_cost=settings.argon2_memory_cost,
        parallelism=settings.argon2_parallelism,
        hash_len=32,
        salt_len=16,
        type=Type.ID,
    )


def hash_password(password: str) -> str:
    """使用 Argon2id 生成密码哈希；任何接口不得返回该值。"""
    return _password_hasher().hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher().verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False
    except Exception:  # noqa: BLE001 - 哈希格式异常一律视为校验失败
        return False


@lru_cache(maxsize=1)
def dummy_password_hash() -> str:
    """用于账号不存在时的等时校验，避免通过耗时枚举用户名。"""
    return hash_password("not-a-real-password-for-timing")
