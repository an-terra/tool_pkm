"""Sinh tên local-part cho email."""
from __future__ import annotations

import random
import re
import secrets
import string
from datetime import datetime


ADJECTIVES = [
    "happy", "lucky", "silent", "brave", "sunny", "cool", "fast",
    "smart", "bright", "calm", "swift", "noble", "fancy", "neat",
    "epic", "magic", "super", "ultra", "mega", "nova", "pixel",
    "cyber", "neon", "lazy", "quiet", "wild", "fresh",
]

NOUNS = [
    "tiger", "panda", "eagle", "wolf", "lion", "fox", "shark",
    "rocket", "comet", "star", "moon", "river", "forest", "ocean",
    "phoenix", "dragon", "ninja", "samurai", "knight", "ranger",
    "wizard", "hacker", "coder", "trader", "dev", "guru", "ghost",
]


_SAFE_PATTERN = re.compile(r"[^a-z0-9._-]")


def sanitize_local_part(value: str) -> str:
    """Chuẩn hóa local-part: lowercase, chỉ giữ [a-z0-9._-]."""
    value = value.strip().lower()
    value = _SAFE_PATTERN.sub("", value)
    value = re.sub(r"\.{2,}", ".", value).strip("._-")
    return value or "user"


def random_local_part(style: str = "word", length: int = 8) -> str:
    """
    style:
      - 'word'   -> adj+noun+số  (happytiger42)
      - 'random' -> chuỗi ngẫu nhiên dài `length`
      - 'hex'    -> hex ngẫu nhiên
      - 'name'   -> firstname.lastname kiểu fake
    """
    if style == "random":
        alphabet = string.ascii_lowercase + string.digits
        return "".join(secrets.choice(alphabet) for _ in range(max(4, length)))

    if style == "hex":
        return secrets.token_hex(max(2, length // 2))

    if style == "name":
        first = random.choice(ADJECTIVES)
        last = random.choice(NOUNS)
        return f"{first}.{last}{random.randint(1, 99)}"

    return f"{random.choice(ADJECTIVES)}{random.choice(NOUNS)}{random.randint(1, 999)}"


def generate_batch(
    count: int,
    *,
    prefix: str = "",
    style: str = "word",
    length: int = 8,
) -> list[str]:
    """Sinh `count` local-part duy nhất."""
    seen: set[str] = set()
    result: list[str] = []
    attempts = 0
    max_attempts = count * 20
    while len(result) < count and attempts < max_attempts:
        attempts += 1
        local = random_local_part(style=style, length=length)
        if prefix:
            local = f"{sanitize_local_part(prefix)}{local}"
        local = sanitize_local_part(local)
        if local and local not in seen:
            seen.add(local)
            result.append(local)
    return result


_RAND_LEN_CHUNK = re.compile(r"\{rand(\d+)\}")


def _random_alnum(n: int) -> str:
    n = max(1, min(int(n), 32))
    alphabet = string.ascii_lowercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(n))


def expand_local_rule(template: str, *, default_rand_len: int = 6) -> str:
    """
    Mẫu local-part trước @:
      - {rand}     → chuỗi ngẫu nhiên, độ dài `default_rand_len` (1–32)
      - {rand8}    → 8 ký tự ngẫu nhiên
      - {year}     → năm hiện tại (vd. 2026)
      - mỗi ký tự * → một ký tự [a-z0-9] ngẫu nhiên
    Sau đó chuẩn hoá bằng sanitize_local_part.
    """
    raw = (template or "").strip()
    if not raw:
        raise ValueError("Mẫu rỗng")
    dlen = max(1, min(int(default_rand_len), 32))
    s = raw.replace("{year}", str(datetime.now().year))
    s = _RAND_LEN_CHUNK.sub(lambda m: _random_alnum(int(m.group(1))), s)
    s = s.replace("{rand}", _random_alnum(dlen))
    s = "".join(_random_alnum(1) if c == "*" else c for c in s)
    return sanitize_local_part(s)


def generate_batch_from_rule(
    count: int,
    template: str,
    *,
    default_rand_len: int = 6,
) -> list[str]:
    """Sinh `count` local-part từ cùng một mẫu (mỗi lần random khác nhau)."""
    seen: set[str] = set()
    result: list[str] = []
    attempts = 0
    max_attempts = count * 40
    while len(result) < count and attempts < max_attempts:
        attempts += 1
        local = expand_local_rule(template, default_rand_len=default_rand_len)
        if local and local not in seen:
            seen.add(local)
            result.append(local)
    return result
