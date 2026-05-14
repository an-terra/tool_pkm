"""Đọc .env dùng chung cho CLI, Flask và script."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv


DEFAULT_SIGNUP_PASSWORD = "Anpkm@2026"

# Local-part không hiển thị trong tool và không cho xóa qua CLI/Web (đúng DOMAIN trong .env)
DEFAULT_PROTECTED_EMAIL_LOCALS = frozenset({"team", "admin"})


class ConfigError(Exception):
    """Thiếu biến môi trường bắt buộc."""

    def __init__(self, missing: list[str]):
        self.missing = missing
        super().__init__(", ".join(missing))


@dataclass
class AppConfig:
    cloudflare_api_token: str
    cloudflare_zone_id: str
    domain: str
    default_destination_email: str
    signup_password: str


def protected_email_locals() -> frozenset[str]:
    """Mặc định team, admin; thêm PROTECTED_EMAIL_LOCALS trong .env (cách nhau bằng dấu phẩy)."""
    base = set(DEFAULT_PROTECTED_EMAIL_LOCALS)
    raw = os.getenv("PROTECTED_EMAIL_LOCALS", "").strip()
    if raw:
        base.update(x.strip().lower() for x in raw.split(",") if x.strip())
    return frozenset(base)


def matcher_is_protected(matcher_email: str, zone_domain: str) -> bool:
    """Alias thuộc zone và local-part nằm trong danh sách bảo vệ → không xóa / không hiện trong tool."""
    if not matcher_email or not zone_domain or "@" not in matcher_email:
        return False
    parts = matcher_email.strip().lower().rsplit("@", 1)
    if len(parts) != 2:
        return False
    local, dom = parts
    if dom != zone_domain.strip().lower():
        return False
    return local in protected_email_locals()


def clean_secret(value: str) -> str:
    v = (value or "").strip().strip("\ufeff")
    if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
        v = v[1:-1].strip()
    if v.lower().startswith("bearer "):
        v = v[7:].strip()
    return v


def load_config(env_dir: Optional[Path] = None) -> AppConfig:
    here = (env_dir or Path(__file__).resolve().parent).resolve()
    load_dotenv(here / ".env", encoding="utf-8-sig")

    token = clean_secret(os.getenv("CLOUDFLARE_API_TOKEN", ""))
    zone_id = clean_secret(os.getenv("CLOUDFLARE_ZONE_ID", ""))
    domain = clean_secret(os.getenv("DOMAIN", ""))
    destination = clean_secret(os.getenv("DEFAULT_DESTINATION_EMAIL", ""))
    signup_raw = os.getenv("DEFAULT_SIGNUP_PASSWORD", "")
    signup = (
        clean_secret(signup_raw)
        if signup_raw is not None and str(signup_raw).strip() != ""
        else DEFAULT_SIGNUP_PASSWORD
    )
    if not signup:
        signup = DEFAULT_SIGNUP_PASSWORD

    missing: list[str] = []
    if not token:
        missing.append("CLOUDFLARE_API_TOKEN")
    if not zone_id:
        missing.append("CLOUDFLARE_ZONE_ID")
    if not domain:
        missing.append("DOMAIN")
    if not destination:
        missing.append("DEFAULT_DESTINATION_EMAIL")
    if missing:
        raise ConfigError(missing)

    return AppConfig(
        cloudflare_api_token=token,
        cloudflare_zone_id=zone_id,
        domain=domain,
        default_destination_email=destination,
        signup_password=signup,
    )
