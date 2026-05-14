"""
Tool tự động tạo email từ domain Cloudflare.
Sử dụng tính năng Email Routing của Cloudflare để forward `name@yourdomain.com`
về email đích (Gmail / Outlook...).

Cách dùng nhanh:
    python main.py status              # Kiểm tra cấu hình + Email Routing
    python main.py create alice        # Tạo alice@<domain> -> default destination
    python main.py random 10           # Tạo 10 email ngẫu nhiên
    python main.py bulk emails.txt     # Tạo từ file (mỗi dòng 1 local-part)
    python main.py list                # Liệt kê tất cả rules
    python main.py links              # In link dashboard Cloudflare cho zone trong .env
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from cloudflare_email import (
    CloudflareAPIError,
    CloudflareEmailClient,
    EmailRule,
    dashboard_deep_links,
)
from config_loader import ConfigError, load_config, matcher_is_protected
from name_generator import generate_batch, sanitize_local_part


app = typer.Typer(
    add_completion=False,
    help="Tool tự động tạo email từ domain Cloudflare (Email Routing).",
    rich_markup_mode="rich",
)


console = Console()


def _load_config_tuple() -> tuple[str, str, str, str, str]:
    """Giữ tương thích nội bộ main: trả về (token, zone_id, domain, destination, signup_password)."""
    try:
        c = load_config()
    except ConfigError as exc:
        console.print(
            Panel.fit(
                f"[red]Thiếu cấu hình: {', '.join(exc.missing)}[/red]\n\n"
                f"Hãy copy [bold].env.example[/bold] thành [bold].env[/bold] "
                f"và điền đầy đủ thông tin.",
                title="Lỗi cấu hình",
                border_style="red",
            )
        )
        raise typer.Exit(code=1) from exc
    return (
        c.cloudflare_api_token,
        c.cloudflare_zone_id,
        c.domain,
        c.default_destination_email,
        c.signup_password,
    )


def _client() -> tuple[CloudflareEmailClient, str, str, str]:
    token, zone_id, domain, destination, signup_password = _load_config_tuple()
    return CloudflareEmailClient(token, zone_id), domain, destination, signup_password


def _print_rules_table(rules: list[EmailRule]) -> None:
    table = Table(title=f"Email forwarding rules ({len(rules)})", show_lines=False)
    table.add_column("#", justify="right", style="dim", no_wrap=True)
    table.add_column("Email", style="cyan", no_wrap=True)
    table.add_column("Forward to", style="green")
    table.add_column("Enabled", justify="center")
    table.add_column("Rule ID", style="dim")
    for i, r in enumerate(rules, 1):
        table.add_row(
            str(i),
            r.matcher_value or "(catch-all/other)",
            r.destination or "-",
            "[green]✓[/green]" if r.enabled else "[red]✗[/red]",
            r.id,
        )
    console.print(table)


def _save_emails_file(
    emails: list[str],
    path: Path,
    *,
    signup_password: Optional[str] = None,
) -> None:
    pwd = (signup_password or "").strip()
    if path.suffix.lower() == ".csv":
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if pwd:
                writer.writerow(["email", "signup_password"])
                for e in emails:
                    writer.writerow([e, pwd])
            else:
                writer.writerow(["email"])
                for e in emails:
                    writer.writerow([e])
    else:
        if pwd:
            body = "\n".join(f"{e}\t{pwd}" for e in emails) + "\n"
        else:
            body = "\n".join(emails) + "\n"
        path.write_text(body, encoding="utf-8")


# ---------------- Commands ---------------- #

@app.command()
def status() -> None:
    """Kiểm tra cấu hình, token, và trạng thái Email Routing."""
    client, domain, destination, signup_pwd = _client()

    destinations: list[dict] = []
    destinations_error: str | None = None
    routing: dict = {}
    routing_summary_unknown = False
    rules_preview_count: int | None = None

    with console.status("[cyan]Đang kiểm tra Cloudflare..."):
        try:
            client.verify_token()
            zone = client.get_zone()
        except CloudflareAPIError as exc:
            console.print(f"[red]✗ Lỗi:[/red] {exc}")
            raise typer.Exit(code=1)

        # GET /zones/{id}/email/routing cần quyền khác với «Email Routing Rules»;
        # token chỉ có Rules Edit + Zone Read thường bị 403 tại đây nhưng rules API vẫn OK.
        try:
            routing = client.get_routing_settings()
        except CloudflareAPIError:
            routing_summary_unknown = True
            routing = {}
            try:
                rules_preview_count = len(client.list_rules())
            except CloudflareAPIError:
                rules_preview_count = None

        # list_destinations cần permission "Email Routing Addresses" (cấp Account),
        # không bắt buộc cho việc tạo rule -> fail mềm.
        try:
            destinations = client.list_destinations()
        except CloudflareAPIError as exc:
            destinations_error = str(exc)

    if routing_summary_unknown:
        routing_line = (
            "[dim]không đọc qua API (chỉ có «Email Routing Rules»; "
            "bật/tắt xem trên dashboard)[/dim]"
        )
    else:
        routing_line = (
            "[green]enabled[/green]"
            if routing.get("enabled")
            else "[yellow]chưa bật[/yellow]"
        )

    panel = Panel.fit(
        f"[bold]Domain:[/bold]      {zone.get('name')}\n"
        f"[bold]Zone ID:[/bold]     {zone.get('id')}\n"
        f"[bold]Status:[/bold]      {zone.get('status')}\n"
        f"[bold]Email Routing:[/bold] {routing_line}\n"
        f"[bold]Routing Name:[/bold] "
        f"{routing.get('name') or '-' if not routing_summary_unknown else '[dim]-[/dim]'}\n"
        f"[bold]Domain cấu hình:[/bold] {domain}\n"
        f"[bold]Destination mặc định:[/bold] {destination}\n"
        f"[bold]Pass ghi chú (đăng ký web):[/bold] [cyan]{signup_pwd}[/cyan] "
        f"[dim](mặc định Anpkm@2026 nếu không set .env; Cloudflare không lưu)[/dim]",
        title="[green]✓ Kết nối Cloudflare OK[/green]",
        border_style="green",
    )
    console.print(panel)

    links = dashboard_deep_links(zone)
    if links:
        lt = Table(title="Mở Cloudflare Dashboard (đăng nhập trước)", show_header=False)
        lt.add_column("Mục", style="cyan", no_wrap=True)
        lt.add_column("URL", style="dim")
        for key, url in [
            ("Zone — Tổng quan", links["zone_overview"]),
            ("Email — Email Routing", links["email_routing"]),
            ("Email — Destination addresses", links["destination_addresses"]),
            ("DNS", links["dns"]),
            ("API Tokens", links["api_tokens"]),
        ]:
            lt.add_row(key, url)
        console.print(lt)

    if routing_summary_unknown and rules_preview_count is not None:
        console.print(
            f"[dim]ℹ Đã đọc được [bold]{rules_preview_count}[/bold] rule(s) — "
            f"create / list / random vẫn dùng bình thường.[/dim]"
        )

    if destinations:
        table = Table(title="Destination addresses đã verify")
        table.add_column("Email", style="cyan")
        table.add_column("Verified", justify="center")
        for d in destinations:
            verified = bool(d.get("verified"))
            table.add_row(
                d.get("email", "-"),
                "[green]✓[/green]" if verified else "[yellow]chờ xác thực[/yellow]",
            )
        console.print(table)
    elif destinations_error:
        console.print(
            "[dim]ℹ Bỏ qua danh sách destination (token không có quyền "
            "'Email Routing Addresses' ở cấp Account — không sao, tool vẫn hoạt động bình thường).[/dim]"
        )

    if (
        not routing_summary_unknown
        and not routing.get("enabled")
    ):
        console.print(
            "[yellow]⚠ Email Routing chưa được bật. "
            "Vào dashboard Cloudflare → Email → Email Routing để bật và cấu hình DNS.[/yellow]"
        )


@app.command()
def links() -> None:
    """In link trực tiếp tới Cloudflare Dashboard (zone / Email Routing / API tokens)."""
    client, _, _, _ = _client()
    try:
        client.verify_token()
        zone = client.get_zone()
    except CloudflareAPIError as exc:
        console.print(f"[red]✗ Lỗi:[/red] {exc}")
        raise typer.Exit(code=1)
    dl = dashboard_deep_links(zone)
    if not dl:
        console.print("[red]Không tạo được link (thiếu account.id hoặc tên zone).[/red]")
        raise typer.Exit(code=1)
    console.print(
        Panel.fit(
            f"[bold]Zone:[/bold] {zone.get('name')}\n"
            f"[bold]Zone ID:[/bold] {zone.get('id')}\n\n"
            f"[cyan]Tổng quan zone:[/cyan]\n{dl['zone_overview']}\n\n"
            f"[cyan]Email Routing:[/cyan]\n{dl['email_routing']}\n\n"
            f"[cyan]Destination addresses (verify email đích):[/cyan]\n{dl['destination_addresses']}\n\n"
            f"[cyan]DNS:[/cyan]\n{dl['dns']}\n\n"
            f"[cyan]API Tokens:[/cyan]\n{dl['api_tokens']}\n",
            title="Cloudflare Dashboard",
            border_style="blue",
        )
    )


@app.command()
def create(
    local: str = typer.Argument(..., help="Phần trước @ của email (vd: alice)"),
    destination: Optional[str] = typer.Option(
        None, "--to", "-t", help="Email đích, mặc định lấy từ .env"
    ),
    disabled: bool = typer.Option(
        False, "--disabled", help="Tạo rule ở trạng thái tắt"
    ),
) -> None:
    """Tạo một email forwarding rule mới."""
    client, domain, default_dest, signup_pwd = _client()
    dest = destination or default_dest
    local = sanitize_local_part(local)
    email = f"{local}@{domain}"

    console.print(f"Đang tạo [cyan]{email}[/cyan] → [green]{dest}[/green] ...")
    try:
        rule = client.create_forward_rule(
            local, domain, dest, enabled=not disabled
        )
    except CloudflareAPIError as exc:
        console.print(f"[red]✗ Lỗi:[/red] {exc}")
        raise typer.Exit(code=1)

    console.print(
        Panel.fit(
            f"[bold]Email:[/bold]    {rule.matcher_value}\n"
            f"[bold]Forward:[/bold]  {rule.destination}\n"
            f"[bold]Enabled:[/bold]  {rule.enabled}\n"
            f"[bold]Rule ID:[/bold]  {rule.id}\n"
            f"[bold]Pass ghi chú:[/bold]  [cyan]{signup_pwd}[/cyan] "
            f"[dim](dùng khi đăng ký dịch vụ)[/dim]",
            title="[green]✓ Tạo thành công[/green]",
            border_style="green",
        )
    )


@app.command()
def random(
    count: int = typer.Argument(10, help="Số lượng email cần tạo"),
    style: str = typer.Option(
        "word", "--style", "-s",
        help="Kiểu sinh: word | random | hex | name",
    ),
    prefix: str = typer.Option("", "--prefix", "-p", help="Tiền tố cho mỗi email"),
    length: int = typer.Option(8, "--length", "-l", help="Độ dài (cho style=random/hex)"),
    destination: Optional[str] = typer.Option(
        None, "--to", "-t", help="Email đích, mặc định từ .env"
    ),
    output: Optional[Path] = typer.Option(
        None, "--output", "-o", help="File lưu danh sách email (txt/csv)"
    ),
    yes: bool = typer.Option(False, "--yes", "-y", help="Bỏ qua xác nhận"),
) -> None:
    """Sinh và tạo nhiều email ngẫu nhiên."""
    if count <= 0:
        console.print("[red]count phải > 0[/red]")
        raise typer.Exit(code=1)

    client, domain, default_dest, signup_pwd = _client()
    dest = destination or default_dest

    local_parts = generate_batch(count, prefix=prefix, style=style, length=length)
    console.print(
        f"[bold]Domain:[/bold] {domain}  "
        f"[bold]Destination:[/bold] {dest}  "
        f"[bold]Style:[/bold] {style}"
    )
    preview = Table(title=f"Xem trước {len(local_parts)} email")
    preview.add_column("#", justify="right", style="dim")
    preview.add_column("Email", style="cyan")
    for i, lp in enumerate(local_parts, 1):
        preview.add_row(str(i), f"{lp}@{domain}")
    console.print(preview)

    if not yes and not Confirm.ask(
        f"[yellow]Tạo {len(local_parts)} email trên Cloudflare?[/yellow]",
        default=True,
    ):
        console.print("Đã hủy.")
        raise typer.Exit(code=0)

    created: list[EmailRule] = []
    errors: list[tuple[str, str]] = []
    with console.status("[cyan]Đang tạo...") as status_ctx:
        for i, lp in enumerate(local_parts, 1):
            status_ctx.update(f"[cyan]({i}/{len(local_parts)}) tạo {lp}@{domain} ...")
            try:
                rule = client.create_forward_rule(lp, domain, dest)
                created.append(rule)
            except CloudflareAPIError as exc:
                errors.append((lp, str(exc)))

    _print_rules_table(created)
    if errors:
        console.print(f"[red]Lỗi: {len(errors)} email không tạo được[/red]")
        for lp, msg in errors:
            console.print(f"  [red]✗[/red] {lp}@{domain}: {msg}")

    if output:
        emails = [r.matcher_value for r in created]
        _save_emails_file(emails, output, signup_password=signup_pwd)
        console.print(f"[green]✓[/green] Đã lưu {len(emails)} email vào {output}")
        if signup_pwd:
            console.print("[dim]  (CSV/TXT có cột / cột TAB kèm signup_password)[/dim]")

    console.print(
        f"[green]Hoàn tất: {len(created)} tạo thành công, {len(errors)} lỗi.[/green]"
    )


@app.command()
def bulk(
    file: Path = typer.Argument(..., exists=True, readable=True, help="File txt/csv chứa local-part (mỗi dòng 1 cái)"),
    destination: Optional[str] = typer.Option(
        None, "--to", "-t", help="Email đích, mặc định từ .env"
    ),
    output: Optional[Path] = typer.Option(
        None, "--output", "-o", help="Lưu danh sách email tạo được (txt/csv)"
    ),
    yes: bool = typer.Option(False, "--yes", "-y", help="Bỏ qua xác nhận"),
) -> None:
    """Tạo email hàng loạt từ file."""
    client, domain, default_dest, signup_pwd = _client()
    dest = destination or default_dest

    raw_lines = [ln.strip() for ln in file.read_text(encoding="utf-8").splitlines()]
    local_parts: list[str] = []
    for ln in raw_lines:
        if not ln or ln.startswith("#"):
            continue
        if "@" in ln:
            ln = ln.split("@", 1)[0]
        ln = sanitize_local_part(ln)
        if ln:
            local_parts.append(ln)

    local_parts = list(dict.fromkeys(local_parts))
    if not local_parts:
        console.print("[red]File không có local-part hợp lệ.[/red]")
        raise typer.Exit(code=1)

    console.print(f"[bold]Sẽ tạo {len(local_parts)} email[/bold] với domain [cyan]{domain}[/cyan] → [green]{dest}[/green]")
    if not yes and not Confirm.ask("Tiếp tục?", default=True):
        console.print("Đã hủy.")
        raise typer.Exit(code=0)

    created, errors = client.bulk_create(local_parts, domain, dest)
    _print_rules_table(created)
    if errors:
        console.print(f"[red]Lỗi: {len(errors)} email không tạo được[/red]")
        for lp, msg in errors:
            console.print(f"  [red]✗[/red] {lp}@{domain}: {msg}")

    console.print(
        f"[green]Hoàn tất: {len(created)} tạo thành công, {len(errors)} lỗi.[/green]"
    )

    if output and created:
        emails_ok = [r.matcher_value for r in created]
        _save_emails_file(emails_ok, output, signup_password=signup_pwd)
        console.print(f"[green]✓[/green] Đã lưu {len(emails_ok)} email → {output}")
        if signup_pwd:
            console.print("[dim]  (CSV có thêm cột signup_password)[/dim]")


@app.command(name="list")
def list_rules(
    search: Optional[str] = typer.Option(None, "--search", "-q", help="Lọc theo chuỗi"),
    export: Optional[Path] = typer.Option(None, "--export", "-o", help="Xuất CSV"),
) -> None:
    """Liệt kê email forwarding rules (ẩn alias bảo vệ: team@, admin@…)."""
    client, domain, _, signup_pwd = _client()
    try:
        all_rules = client.list_rules()
    except CloudflareAPIError as exc:
        console.print(f"[red]✗ Lỗi:[/red] {exc}")
        raise typer.Exit(code=1)

    hidden_n = sum(
        1 for r in all_rules if matcher_is_protected(r.matcher_value, domain)
    )
    rules = [r for r in all_rules if not matcher_is_protected(r.matcher_value, domain)]

    if search:
        s = search.lower()
        rules = [
            r
            for r in rules
            if s in r.matcher_value.lower()
            or s in r.destination.lower()
            or s in r.name.lower()
        ]

    if hidden_n:
        console.print(
            f"[dim]ℹ Ẩn {hidden_n} rule bảo vệ (team@, admin@…) — không liệt kê / không xóa qua tool.[/dim]"
        )

    _print_rules_table(rules)

    if export:
        with export.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(
                ["email", "signup_password", "destination", "enabled", "rule_id", "name"]
            )
            for r in rules:
                writer.writerow(
                    [
                        r.matcher_value,
                        signup_pwd,
                        r.destination,
                        r.enabled,
                        r.id,
                        r.name,
                    ]
                )
        console.print(f"[green]✓[/green] Đã xuất {len(rules)} dòng → {export}")


@app.command()
def delete(
    rule_id: str = typer.Argument(..., help="Rule ID cần xóa (lấy từ lệnh list)"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Bỏ qua xác nhận"),
) -> None:
    """Xóa một rule theo ID (không áp dụng cho team@ / admin@)."""
    client, domain, _, _ = _client()
    all_r = client.list_rules()
    target = next((r for r in all_r if r.id == rule_id), None)
    if target and matcher_is_protected(target.matcher_value, domain):
        console.print(
            "[red]✗ Không được xóa alias bảo vệ (team@, admin@…).[/red] "
            "[dim]Sửa trên dashboard Cloudflare nếu thật sự cần xóa.[/dim]"
        )
        raise typer.Exit(code=1)
    if not yes and not Confirm.ask(f"[red]Xóa rule {rule_id}?[/red]", default=False):
        console.print("Đã hủy.")
        raise typer.Exit(code=0)
    try:
        client.delete_rule(rule_id)
    except CloudflareAPIError as exc:
        console.print(f"[red]✗ Lỗi:[/red] {exc}")
        raise typer.Exit(code=1)
    console.print(f"[green]✓ Đã xóa rule {rule_id}[/green]")


@app.command(name="delete-all")
def delete_all(
    match: Optional[str] = typer.Option(None, "--match", "-m", help="Chỉ xóa rule chứa chuỗi này"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Bỏ qua xác nhận"),
) -> None:
    """Xóa nhiều rule cùng lúc (nguy hiểm!); bỏ qua alias bảo vệ."""
    client, domain, _, _ = _client()
    all_rules = client.list_rules()
    rules = [
        r for r in all_rules if not matcher_is_protected(r.matcher_value, domain)
    ]
    prot_n = len(all_rules) - len(rules)
    if prot_n:
        console.print(
            f"[dim]ℹ Bỏ qua {prot_n} rule bảo vệ (team@, admin@…) — không xóa qua lệnh này.[/dim]"
        )
    if match:
        s = match.lower()
        rules = [r for r in rules if s in r.matcher_value.lower()]

    if not rules:
        console.print("[yellow]Không có rule nào khớp.[/yellow]")
        raise typer.Exit(code=0)

    _print_rules_table(rules)
    if not yes and not Confirm.ask(
        f"[red bold]XÁC NHẬN xóa {len(rules)} rules ở trên?[/red bold]",
        default=False,
    ):
        console.print("Đã hủy.")
        raise typer.Exit(code=0)

    ok, fail = 0, 0
    with console.status("[red]Đang xóa...") as st:
        for i, r in enumerate(rules, 1):
            st.update(f"[red]({i}/{len(rules)}) xóa {r.matcher_value} ...")
            try:
                client.delete_rule(r.id)
                ok += 1
            except CloudflareAPIError as exc:
                fail += 1
                console.print(f"  [red]✗[/red] {r.matcher_value}: {exc}")
    console.print(f"[green]Đã xóa {ok} rule, lỗi {fail}.[/green]")


@app.command()
def interactive() -> None:
    """Chế độ tương tác đơn giản cho người mới."""
    console.print(
        Panel.fit(
            "[bold cyan]Cloudflare Email Tool — Interactive Mode[/bold cyan]\n"
            "Chọn một thao tác bên dưới.",
            border_style="cyan",
        )
    )
    while True:
        choice = Prompt.ask(
            "\n[bold]Bạn muốn làm gì?[/bold]\n"
            "  [1] Kiểm tra cấu hình\n"
            "  [2] Tạo 1 email\n"
            "  [3] Sinh email ngẫu nhiên\n"
            "  [4] Liệt kê rules\n"
            "  [5] Xóa 1 rule\n"
            "  [0] Thoát\n"
            "Nhập số",
            choices=["0", "1", "2", "3", "4", "5"],
            default="1",
        )
        if choice == "0":
            break
        if choice == "1":
            status()
        elif choice == "2":
            local = Prompt.ask("Phần trước @ (vd: alice)")
            create(local=local, destination=None, disabled=False)
        elif choice == "3":
            count = int(Prompt.ask("Số lượng", default="5"))
            style = Prompt.ask(
                "Kiểu sinh", choices=["word", "random", "hex", "name"], default="word"
            )
            random(count=count, style=style, prefix="", length=8, destination=None, output=None, yes=False)
        elif choice == "4":
            list_rules(search=None, export=None)
        elif choice == "5":
            rid = Prompt.ask("Rule ID")
            delete(rule_id=rid, yes=False)


def _main() -> None:
    try:
        app()
    except KeyboardInterrupt:
        console.print("\n[yellow]Đã hủy bởi người dùng.[/yellow]")
        sys.exit(130)


if __name__ == "__main__":
    _main()
