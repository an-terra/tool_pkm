"""
Cloudflare Email Routing API wrapper.
Tài liệu tham khảo: https://developers.cloudflare.com/api/operations/email-routing-routing-rules-list-routing-rules
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Iterable

import requests


CF_API_BASE = "https://api.cloudflare.com/client/v4"


def dashboard_deep_links(zone: dict[str, Any]) -> dict[str, str]:
    """
    Link trực tiếp vào dashboard Cloudflare (phải đã đăng nhập).
    `zone` là object trả về từ GET /zones/:id (có `name` và `account.id`).
    """
    from urllib.parse import quote

    acct = (zone.get("account") or {}).get("id") or ""
    name = (zone.get("name") or "").strip()
    if not acct or not name:
        return {}
    enc = quote(name, safe=".-")
    root = f"https://dash.cloudflare.com/{acct}/{enc}"
    return {
        "zone_overview": f"{root}/overview",
        "email_routing": f"{root}/email/routing/overview",
        "destination_addresses": f"{root}/email/routing/addresses",
        "dns": f"{root}/dns",
        "api_tokens": "https://dash.cloudflare.com/profile/api-tokens",
    }


class CloudflareAPIError(Exception):
    """Lỗi khi gọi API Cloudflare."""


@dataclass
class EmailRule:
    """Đại diện cho một rule email routing."""

    id: str
    tag: str
    name: str
    enabled: bool
    matcher_value: str
    destination: str
    priority: int

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> "EmailRule":
        matchers = data.get("matchers") or []
        actions = data.get("actions") or []
        matcher_value = ""
        if matchers and matchers[0].get("type") == "literal":
            matcher_value = matchers[0].get("value", "")
        destination = ""
        if actions and actions[0].get("type") == "forward":
            values = actions[0].get("value", [])
            if values:
                destination = values[0]
        return cls(
            id=data.get("id", ""),
            tag=data.get("tag", ""),
            name=data.get("name", ""),
            enabled=bool(data.get("enabled", False)),
            matcher_value=matcher_value,
            destination=destination,
            priority=int(data.get("priority", 0)),
        )


class CloudflareEmailClient:
    """Client để quản lý Email Routing trên Cloudflare."""

    def __init__(self, api_token: str, zone_id: str, timeout: int = 30):
        api_token = (api_token or "").strip().strip("\ufeff")
        zone_id = (zone_id or "").strip().strip("\ufeff")
        if not api_token:
            raise ValueError("Thiếu CLOUDFLARE_API_TOKEN")
        if not zone_id:
            raise ValueError("Thiếu CLOUDFLARE_ZONE_ID")
        self.api_token = api_token
        self.zone_id = zone_id
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {api_token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            }
        )

    def _request(self, method: str, path: str, **kwargs) -> dict[str, Any]:
        url = f"{CF_API_BASE}{path}"
        try:
            resp = self.session.request(method, url, timeout=self.timeout, **kwargs)
        except requests.RequestException as exc:
            raise CloudflareAPIError(f"Lỗi mạng: {exc}") from exc

        try:
            payload = resp.json()
        except ValueError as exc:
            raise CloudflareAPIError(
                f"Phản hồi không phải JSON (HTTP {resp.status_code}): {resp.text[:200]}"
            ) from exc

        if not payload.get("success", False):
            errors = payload.get("errors") or []
            messages = "; ".join(
                f"[{e.get('code')}] {e.get('message')}" for e in errors
            )
            hint = ""
            if any(e.get("code") == 10000 for e in errors):
                hint = (
                    " Gợi ý: token trong .env khác với token bạn dùng trong curl, bị cắt khi copy, "
                    "có dấu nháy/Bearer thừa, hoặc file .env lưu sai encoding — thử tạo token mới và dán lại một dòng duy nhất."
                )
            if any(e.get("code") == 2054 for e in errors):
                hint += (
                    " Gợi ý: email trong DEFAULT_DESTINATION_EMAIL (hoặc --to) chưa được Cloudflare verify. "
                    "Vào Dashboard → Email → Email Routing → tab Destination addresses → Add + mở hộp thư bấm link xác thực; "
                    "hoặc sửa .env trùng đúng một địa chỉ đã hiện Verified."
                )
            raise CloudflareAPIError(
                f"Cloudflare API lỗi (HTTP {resp.status_code}): {messages or payload}.{hint}"
            )
        return payload

    # ---------- Zone / Routing status ----------
    def verify_token(self) -> dict[str, Any]:
        """Kiểm tra API token còn hiệu lực."""
        return self._request("GET", "/user/tokens/verify")

    def get_zone(self) -> dict[str, Any]:
        """Lấy thông tin zone (domain)."""
        payload = self._request("GET", f"/zones/{self.zone_id}")
        return payload.get("result", {})

    def get_routing_settings(self) -> dict[str, Any]:
        """Trạng thái Email Routing của zone."""
        payload = self._request("GET", f"/zones/{self.zone_id}/email/routing")
        return payload.get("result", {})

    def enable_routing(self) -> dict[str, Any]:
        """Bật Email Routing cho zone (nếu đã được cấu hình DNS)."""
        payload = self._request("POST", f"/zones/{self.zone_id}/email/routing/enable")
        return payload.get("result", {})

    # ---------- Destination addresses ----------
    def list_destinations(self) -> list[dict[str, Any]]:
        """Liệt kê email đích (destination addresses) của tài khoản."""
        zone = self.get_zone()
        account_id = (zone.get("account") or {}).get("id")
        if not account_id:
            raise CloudflareAPIError("Không lấy được account_id từ zone")
        payload = self._request(
            "GET", f"/accounts/{account_id}/email/routing/addresses"
        )
        return payload.get("result", []) or []

    def add_destination(self, email: str) -> dict[str, Any]:
        """Thêm email đích mới (Cloudflare sẽ gửi mail xác thực)."""
        zone = self.get_zone()
        account_id = (zone.get("account") or {}).get("id")
        if not account_id:
            raise CloudflareAPIError("Không lấy được account_id từ zone")
        payload = self._request(
            "POST",
            f"/accounts/{account_id}/email/routing/addresses",
            json={"email": email},
        )
        return payload.get("result", {})

    # ---------- Routing rules ----------
    def list_rules(self, per_page: int = 50) -> list[EmailRule]:
        """Liệt kê tất cả rules forwarding."""
        results: list[EmailRule] = []
        page = 1
        while True:
            payload = self._request(
                "GET",
                f"/zones/{self.zone_id}/email/routing/rules",
                params={"page": page, "per_page": per_page},
            )
            items = payload.get("result", []) or []
            results.extend(EmailRule.from_api(item) for item in items)
            info = payload.get("result_info") or {}
            total_pages = int(info.get("total_pages", 1) or 1)
            if page >= total_pages:
                break
            page += 1
        return results

    def create_forward_rule(
        self,
        local_part: str,
        domain: str,
        destination: str,
        *,
        name: str | None = None,
        enabled: bool = True,
        priority: int = 0,
    ) -> EmailRule:
        """
        Tạo một rule chuyển tiếp email `local_part@domain` -> `destination`.
        """
        full_email = f"{local_part}@{domain}"
        body = {
            "name": name or f"Forward {full_email}",
            "enabled": enabled,
            "priority": priority,
            "matchers": [
                {"type": "literal", "field": "to", "value": full_email}
            ],
            "actions": [
                {"type": "forward", "value": [destination]}
            ],
        }
        payload = self._request(
            "POST",
            f"/zones/{self.zone_id}/email/routing/rules",
            json=body,
        )
        return EmailRule.from_api(payload.get("result", {}))

    def delete_rule(self, rule_id: str) -> bool:
        """Xóa một rule theo id."""
        payload = self._request(
            "DELETE", f"/zones/{self.zone_id}/email/routing/rules/{rule_id}"
        )
        return bool(payload.get("success"))

    def bulk_create(
        self,
        local_parts: Iterable[str],
        domain: str,
        destination: str,
        *,
        sleep_seconds: float = 0.25,
    ) -> tuple[list[EmailRule], list[tuple[str, str]]]:
        """
        Tạo nhiều rule liên tiếp. Trả về (rules_thành_công, danh_sách_lỗi).
        Mỗi lỗi là tuple (local_part, message).
        """
        created: list[EmailRule] = []
        errors: list[tuple[str, str]] = []
        for local in local_parts:
            try:
                rule = self.create_forward_rule(local, domain, destination)
                created.append(rule)
            except CloudflareAPIError as exc:
                errors.append((local, str(exc)))
            if sleep_seconds > 0:
                time.sleep(sleep_seconds)
        return created, errors
