"""
Giao diện Web đơn giản (Flask) cho Cloudflare Email Tool.

Chạy:
    python web_app.py
Hoặc: .\\run_web.bat

Mặc định http://127.0.0.1:5050
"""
from __future__ import annotations

import os
import traceback

from flask import Flask, flash, redirect, render_template, request, url_for

from cloudflare_email import CloudflareAPIError, CloudflareEmailClient, dashboard_deep_links
from config_loader import ConfigError, load_config, matcher_is_protected
from name_generator import (
    expand_local_rule,
    generate_batch,
    generate_batch_from_rule,
    sanitize_local_part,
)
from selenium_register import fill_registration_form
from smtp_mailer import send_smtp_email

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-pkm-thay-khi-trien-khai")


def _client_from_cfg(cfg) -> CloudflareEmailClient:
    return CloudflareEmailClient(cfg.cloudflare_api_token, cfg.cloudflare_zone_id)


def _load_rules(cfg):
    if not cfg:
        return []
    try:
        return list(_client_from_cfg(cfg).list_rules())[:500]
    except CloudflareAPIError:
        return []


def _local_from_matcher(matcher: str, domain: str) -> str:
    """Phần trước @ từ matcher (Cloudflare thường là email đầy đủ)."""
    _ = domain  # giữ tham số cho tương lai (vd. chuẩn hoá domain)
    m = (matcher or "").strip()
    if "@" in m:
        return m.split("@", 1)[0].strip().lower()
    return m.strip().lower()


@app.route("/", methods=["GET", "POST"])
def index():
    err_cfg = None
    cfg = None
    try:
        cfg = load_config()
    except ConfigError as exc:
        err_cfg = f"Thiếu cấu hình: {', '.join(exc.missing)} — điền file .env"

    if request.method == "POST":
        if not cfg:
            flash(err_cfg or "Chưa có .env", "danger")
            return redirect(url_for("index"))
        client = _client_from_cfg(cfg)
        action = request.form.get("action") or ""
        try:
            if action == "create":
                rule_tpl = (request.form.get("create_rule") or "").strip()
                dest = (request.form.get("destination") or "").strip() or cfg.default_destination_email
                if rule_tpl:
                    try:
                        rlen = max(1, min(int(request.form.get("create_rule_rand_len") or "6"), 32))
                        local = expand_local_rule(rule_tpl, default_rand_len=rlen)
                    except ValueError as ve:
                        flash(str(ve), "warning")
                        return redirect(url_for("index"))
                    if not local:
                        flash("Mẫu không cho ra local-part hợp lệ.", "warning")
                    else:
                        client.create_forward_rule(local, cfg.domain, dest)
                        flash(
                            f"Đã tạo (theo mẫu) {local}@{cfg.domain} → {dest}. "
                            f"Pass ghi chú đăng ký: {cfg.signup_password}",
                            "success",
                        )
                else:
                    local = sanitize_local_part(request.form.get("local_part", ""))
                    if not local:
                        flash("Nhập phần trước @ hoặc điền mẫu (rule).", "warning")
                    else:
                        client.create_forward_rule(local, cfg.domain, dest)
                        flash(
                            f"Đã tạo {local}@{cfg.domain} → {dest}. "
                            f"Pass ghi chú đăng ký: {cfg.signup_password}",
                            "success",
                        )
            elif action == "random":
                n = max(1, min(int(request.form.get("count", "5") or "5"), 100))
                dest = (request.form.get("destination_random") or "").strip() or cfg.default_destination_email
                rlen = max(1, min(int(request.form.get("rule_rand_len") or "6"), 32))
                rule_tpl = (request.form.get("local_rule") or "").strip()
                try:
                    if rule_tpl:
                        parts = generate_batch_from_rule(n, rule_tpl, default_rand_len=rlen)
                    else:
                        style = (request.form.get("style") or "word").strip()
                        prefix = sanitize_local_part(request.form.get("random_prefix") or "")
                        parts = generate_batch(n, style=style, prefix=prefix)
                except ValueError as ve:
                    flash(str(ve), "warning")
                    return redirect(url_for("index"))
                ok, fail = 0, 0
                for lp in parts:
                    try:
                        client.create_forward_rule(lp, cfg.domain, dest)
                        ok += 1
                    except CloudflareAPIError:
                        fail += 1
                flash(
                    f"Sinh ngẫu nhiên: {ok} thành công, {fail} lỗi (→ {dest}). "
                    f"Pass ghi chú: {cfg.signup_password}",
                    "success" if fail == 0 else "warning",
                )
            elif action == "delete":
                rid = (request.form.get("rule_id") or "").strip()
                if rid:
                    all_r = client.list_rules()
                    target = next((r for r in all_r if r.id == rid), None)
                    if target and matcher_is_protected(target.matcher_value, cfg.domain):
                        flash("Không được xóa alias bảo vệ (team@, admin@…). Sửa trên Cloudflare nếu cần.", "danger")
                    else:
                        client.delete_rule(rid)
                        flash("Đã xóa rule.", "success")
            elif action == "delete_bulk":
                confirm = (request.form.get("confirm_domain") or "").strip()
                match = (request.form.get("delete_match") or "").strip().lower()
                prefix_f = (request.form.get("delete_prefix") or "").strip().lower()
                suffix_f = (request.form.get("delete_suffix") or "").strip().lower()
                if confirm != cfg.domain:
                    flash(
                        f'Để xóa hàng loạt, gõ đúng tên domain vào ô xác nhận: "{cfg.domain}"',
                        "danger",
                    )
                else:
                    all_rules = client.list_rules()
                    targets: list = []
                    for r in all_rules:
                        if matcher_is_protected(r.matcher_value, cfg.domain):
                            continue
                        local = _local_from_matcher(r.matcher_value or "", cfg.domain)
                        mv = (r.matcher_value or "").lower()
                        nm = (r.name or "").lower()
                        ok = True
                        if match:
                            ok = ok and (match in mv or match in nm)
                        if prefix_f:
                            ok = ok and local.startswith(prefix_f)
                        if suffix_f:
                            ok = ok and local.endswith(suffix_f)
                        if ok:
                            targets.append(r)
                    ok, bad = 0, 0
                    for r in targets:
                        try:
                            client.delete_rule(r.id)
                            ok += 1
                        except CloudflareAPIError:
                            bad += 1
                    filt = []
                    if match:
                        filt.append(f'chứa "{match}"')
                    if prefix_f:
                        filt.append(f'bắt đầu "{prefix_f}"')
                    if suffix_f:
                        filt.append(f'kết thúc "{suffix_f}"')
                    hint = f" (lọc: {', '.join(filt)})" if filt else " — mọi rule không bảo vệ"
                    flash(
                        f"Đã xóa {ok} rule(s), lỗi {bad}.{hint}",
                        "success" if bad == 0 else "warning",
                    )
            elif action == "send_smtp":
                to_addr = (request.form.get("smtp_to") or "").strip()
                subj = (request.form.get("smtp_subject") or "Test PKM").strip()
                body = (request.form.get("smtp_body") or "Email thử từ tool PKM.").strip()
                send_smtp_email(to_addr, subj, body)
                flash(f"Đã gửi SMTP tới {to_addr}", "success")
            elif action == "selenium":
                url = (request.form.get("reg_url") or "").strip()
                email = (request.form.get("reg_email") or "").strip()
                pwd = (request.form.get("reg_password") or "").strip() or cfg.signup_password
                css_e = (request.form.get("css_email") or "#email").strip()
                css_p = (request.form.get("css_password") or 'input[type="password"]').strip()
                css_s = (request.form.get("css_submit") or 'button[type="submit"]').strip()
                headless = request.form.get("headless") == "1"
                if not url or not email:
                    flash("Cần URL và email đăng ký", "warning")
                else:
                    res = fill_registration_form(
                        url=url,
                        email=email,
                        password=pwd,
                        css_email=css_e,
                        css_password=css_p,
                        css_submit=css_s,
                        headless=headless,
                    )
                    flash(res.message, "success" if res.ok else "danger")
        except CloudflareAPIError as exc:
            flash(str(exc), "danger")
        except ValueError as exc:
            flash(f"SMTP: {exc}", "danger")
        except Exception as exc:  # noqa: BLE001
            flash(f"{exc}\n" + traceback.format_exc()[-500:], "danger")
        return redirect(url_for("index"))

    rules_all = _load_rules(cfg)
    rules = (
        [r for r in rules_all if not matcher_is_protected(r.matcher_value, cfg.domain)]
        if cfg
        else []
    )
    rules_hidden = (len(rules_all) - len(rules)) if cfg else 0
    dash_links: dict = {}
    if cfg:
        try:
            z = _client_from_cfg(cfg).get_zone()
            dash_links = dashboard_deep_links(z)
        except CloudflareAPIError:
            pass
    return render_template(
        "index.html",
        cfg=cfg,
        rules=rules,
        err_cfg=err_cfg,
        rules_hidden=rules_hidden,
        dash_links=dash_links,
    )


def main() -> None:
    host = os.getenv("WEB_HOST", "127.0.0.1")
    port = int(os.getenv("WEB_PORT", "5050"))
    debug = os.getenv("FLASK_DEBUG", "").lower() in ("1", "true", "yes")
    app.run(host=host, port=port, debug=debug)


if __name__ == "__main__":
    main()
