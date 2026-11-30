from __future__ import annotations

import html
import logging
import re
import smtplib
import ssl
from datetime import timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, make_msgid

from flask import current_app
from flask_babel import gettext as _
from itsdangerous import BadSignature, URLSafeSerializer
from sqlalchemy.orm import joinedload

from extensions import db
from helpers import (
    apply_template,
    fmt_amount,
    get_setting,
    get_tpl,
    local_day_start_utc,
    now_local,
    prune_log,
    to_local,
)
from models import EmailLog, Transaction, User

# Values of the smtp_security setting.
SMTP_SECURITY_MODES = ("starttls", "ssl", "none")

logger = logging.getLogger(__name__)


def _unsubscribe_signer() -> URLSafeSerializer:
    return URLSafeSerializer(current_app.config["SECRET_KEY"], salt="unsubscribe")


def unsubscribe_url(user: User) -> str | None:
    """The weekly email's unsubscribe link, or None without a site URL. It dies with an email change."""
    base = get_setting("app_url", "").rstrip("/")
    return f"{base}/unsubscribe/{_unsubscribe_signer().dumps([user.id, user.email])}" if base else None


def unsubscribe_user(token: str) -> User | None:
    """The user an unsubscribe token belongs to, or None."""
    try:
        user_id, email = _unsubscribe_signer().loads(token)
    except BadSignature, ValueError, TypeError:
        return None
    user = db.session.get(User, user_id) if isinstance(user_id, int) else None
    return user if user and user.email == email else None


def plain_text(html_body: str) -> str:
    """The text/plain part of an HTML mail: links keep their address, blocks and rows their own lines."""
    text = re.sub(r"<head\b.*?</head>", "", html_body, flags=re.S | re.I)
    text = re.sub(r'<a\s[^>]*href="([^"]+)"[^>]*>(.*?)</a>', r"\2: \1", text, flags=re.S | re.I)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</(p|div|h[1-6]|tr)>", "\n", text, flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    lines = (" ".join(line.split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line) + "\n"


def build_email_html(user: User) -> str:
    tx_pref = user.email_transactions

    if tx_pref == "none":
        recent_transactions: list[Transaction] = []
        show_tx_section = False
    else:
        show_tx_section = True
        base_stmt = (
            db.select(Transaction)
            .options(joinedload(Transaction.from_user), joinedload(Transaction.to_user))
            .where((Transaction.from_user_id == user.id) | (Transaction.to_user_id == user.id))
            .order_by(Transaction.date.desc())
        )

        if tx_pref == "last3":
            recent_transactions = db.session.execute(base_stmt.limit(3)).scalars().all()
        elif tx_pref == "this_week":
            today = now_local().date()
            week_start = local_day_start_utc(today - timedelta(days=today.weekday()))
            recent_transactions = db.session.execute(base_stmt.where(Transaction.date >= week_start)).scalars().all()
        elif tx_pref == "this_month":
            month_start = local_day_start_utc(now_local().date().replace(day=1))
            recent_transactions = db.session.execute(base_stmt.where(Transaction.date >= month_start)).scalars().all()
        else:
            recent_transactions = db.session.execute(base_stmt.limit(3)).scalars().all()

    # Everything user-controlled is escaped before it goes into the HTML body.
    sym = html.escape(get_setting("currency_symbol", "\u20ac"))
    pos_color = get_tpl("color_balance_positive")
    neg_color = get_tpl("color_balance_negative")
    if user.balance < 0:
        balance_class = f"color: {neg_color};"
        balance_status = _("You owe %(sym)s%(amount)s", sym=sym, amount=fmt_amount(abs(user.balance)))
    elif user.balance > 0:
        balance_class = f"color: {pos_color};"
        balance_status = _("You are owed %(sym)s%(amount)s", sym=sym, amount=fmt_amount(user.balance))
    else:
        balance_class = "color: #6c757d;"
        balance_status = _("Your balance is settled")

    transactions_section_html = ""
    if show_tx_section:
        transactions_html = ""
        if recent_transactions:
            for trans in recent_transactions:
                if trans.from_user_id == user.id:
                    direction = "\u2192"
                    other_user = html.escape(trans.to_user.name if trans.to_user else _("System"))
                    amount_class = f"color: {neg_color};"
                    amount_sign = "-"
                else:
                    direction = "\u2190"
                    other_user = html.escape(trans.from_user.name if trans.from_user else _("System"))
                    amount_class = f"color: {pos_color};"
                    amount_sign = "+"

                transactions_html += f"""
                <tr>
                    <td style="padding: 8px; border-bottom: 1px solid #dee2e6;">
                        {to_local(trans.date).strftime("%Y-%m-%d")}
                    </td>
                    <td style="padding: 8px; border-bottom: 1px solid #dee2e6;">
                        {html.escape(trans.description)}
                    </td>
                    <td style="padding: 8px; border-bottom: 1px solid #dee2e6;">
                        {direction} {other_user}
                    </td>
                    <td style="padding: 8px; border-bottom: 1px solid #dee2e6; text-align: right; {amount_class}">
                        {amount_sign}{sym}{fmt_amount(trans.amount)}
                    </td>
                </tr>
                """
        else:
            transactions_html = f"""
            <tr>
                <td colspan="4" style="padding: 16px; text-align: center; color: #6c757d;">
                    {_("No recent transactions")}
                </td>
            </tr>
            """

        transactions_section_html = f"""
            <h3 style="color: #495057; margin-top: 30px;">{_("Recent Transactions")}</h3>
            <table style="width: 100%; border-collapse: collapse; margin-top: 15px;">
                <thead>
                    <tr style="background: #f8f9fa;">
                        <th style="padding: 10px; text-align: left; border-bottom: 2px solid #dee2e6;">{_("Date")}</th>
                        <th style="padding: 10px; text-align: left; border-bottom: 2px solid #dee2e6;">{_("Description")}</th>
                        <th style="padding: 10px; text-align: left; border-bottom: 2px solid #dee2e6;">{_("With")}</th>
                        <th style="padding: 10px; text-align: right; border-bottom: 2px solid #dee2e6;">{_("Amount")}</th>
                    </tr>
                </thead>
                <tbody>
                    {transactions_html}
                </tbody>
            </table>"""

    grad_start = get_tpl("color_email_grad_start")
    grad_end = get_tpl("color_email_grad_end")
    tpl_vars = dict(
        Name=html.escape(user.name),
        Balance=f"{sym}{fmt_amount(user.balance)}",
        BalanceStatus=balance_status,
        Date=now_local().strftime("%Y-%m-%d"),
    )

    greeting = apply_template(get_tpl("tpl_email_greeting"), **tpl_vars)
    intro = apply_template(get_tpl("tpl_email_intro"), **tpl_vars)
    footer1 = apply_template(get_tpl("tpl_email_footer1"), **tpl_vars)
    footer2 = apply_template(get_tpl("tpl_email_footer2"), **tpl_vars)

    greeting_html = f'<p style="font-size: 16px; margin-bottom: 20px;">{greeting}</p>' if greeting.strip() else ""
    intro_html = f"<p>{intro}</p>" if intro.strip() else ""
    footer1_html = f"<p>{footer1}</p>" if footer1.strip() else ""
    footer2_html = f'<p style="margin-top: 10px;">{footer2}</p>' if footer2.strip() else ""
    unsubscribe = unsubscribe_url(user)
    unsubscribe_html = (
        f'<p style="margin-top: 10px; font-size: 12px;">'
        f'<a href="{unsubscribe}" style="color: #6c757d;">{_("Unsubscribe from these emails")}</a></p>'
        if unsubscribe
        else ""
    )

    email_body = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
    </head>
    <body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
        <div style="background: linear-gradient(135deg, {grad_start} 0%, {grad_end} 100%); color: white; padding: 30px; border-radius: 10px 10px 0 0; text-align: center;">
            <h1 style="margin: 0; font-size: 28px;">\U0001f3e6 Bank of Tina</h1>
            <p style="margin: 10px 0 0 0; opacity: 0.9;">{_("Weekly Balance Update")}</p>
        </div>

        <div style="background: white; padding: 30px; border: 1px solid #dee2e6; border-top: none; border-radius: 0 0 10px 10px;">
            {greeting_html}
            {intro_html}

            <div style="background: #f8f9fa; padding: 20px; border-radius: 8px; margin: 20px 0; text-align: center;">
                <p style="margin: 0 0 10px 0; color: #6c757d; text-transform: uppercase; font-size: 12px; font-weight: bold;">{_("Current Balance")}</p>
                <h2 style="margin: 0; font-size: 36px; {balance_class}">{sym}{fmt_amount(user.balance)}</h2>
            </div>

            {transactions_section_html}

            <div style="margin-top: 30px; padding-top: 20px; border-top: 1px solid #dee2e6; text-align: center; color: #6c757d; font-size: 14px;">
                {footer1_html}
                {footer2_html}
                {unsubscribe_html}
            </div>
        </div>
    </body>
    </html>
    """
    return email_body


def build_admin_summary_email(users: list[User], include_emails: bool = False) -> str:
    sym = html.escape(get_setting("currency_symbol", "\u20ac"))
    date_str = now_local().strftime("%Y-%m-%d")
    grad_start = get_tpl("color_email_grad_start")
    grad_end = get_tpl("color_email_grad_end")
    tpl_vars = dict(Date=date_str, UserCount=len(users))

    intro = apply_template(get_tpl("tpl_admin_intro"), **tpl_vars)
    footer = apply_template(get_tpl("tpl_admin_footer"), **tpl_vars)

    intro_html = f'<p style="margin-bottom:20px;">{intro}</p>' if intro.strip() else ""
    footer_html = f"<p>{footer}</p>" if footer.strip() else ""

    pos_color = get_tpl("color_balance_positive")
    neg_color = get_tpl("color_balance_negative")
    rows_html = ""
    for user in users:
        color = neg_color if user.balance < 0 else (pos_color if user.balance > 0 else "#6c757d")
        email_cell = (
            f'<td style="padding: 10px 8px; border-bottom: 1px solid #dee2e6; color: #6c757d; font-size: 0.9em;">{html.escape(user.email)}</td>'
            if include_emails
            else ""
        )
        rows_html += f"""
            <tr>
                <td style="padding: 10px 8px; border-bottom: 1px solid #dee2e6;">{html.escape(user.name)}</td>
                {email_cell}
                <td style="padding: 10px 8px; border-bottom: 1px solid #dee2e6; text-align: right; font-weight: bold; color: {color};">{sym}{fmt_amount(user.balance)}</td>
            </tr>"""

    email_header = (
        f'<th style="padding: 10px 8px; text-align: left; border-bottom: 2px solid #dee2e6;">{_("Email")}</th>'
        if include_emails
        else ""
    )

    return f"""<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"></head>
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif; line-height: 1.6; color: #333; max-width: 700px; margin: 0 auto; padding: 20px;">
    <div style="background: linear-gradient(135deg, {grad_start} 0%, {grad_end} 100%); color: white; padding: 30px; border-radius: 10px 10px 0 0; text-align: center;">
        <h1 style="margin: 0; font-size: 28px;">\U0001f3e6 Bank of Tina</h1>
        <p style="margin: 10px 0 0 0; opacity: 0.9;">{_("Admin Summary")} \u2014 {date_str}</p>
    </div>
    <div style="background: white; padding: 30px; border: 1px solid #dee2e6; border-top: none; border-radius: 0 0 10px 10px;">
        {intro_html}
        <h3 style="color: #495057; margin-top: 0;">{_("All Active Users")}</h3>
        <table style="width: 100%; border-collapse: collapse;">
            <thead>
                <tr style="background: #f8f9fa;">
                    <th style="padding: 10px 8px; text-align: left; border-bottom: 2px solid #dee2e6;">{_("Name")}</th>
                    {email_header}
                    <th style="padding: 10px 8px; text-align: right; border-bottom: 2px solid #dee2e6;">{_("Balance")}</th>
                </tr>
            </thead>
            <tbody>{rows_html}
            </tbody>
        </table>
        <div style="margin-top: 24px; padding-top: 16px; border-top: 1px solid #dee2e6; text-align: center; color: #6c757d; font-size: 13px;">
            {footer_html}
        </div>
    </div>
</body>
</html>"""


class Mailer:
    """Sends messages over one SMTP connection, opened on first use.

    Certificates are always verified. The connection mode comes from the
    smtp_security setting: STARTTLS (usually port 587), implicit TLS (465,
    whatever the setting) or none. A failed connection is remembered so a batch fails fast instead
    of waiting for the timeout once per recipient.
    """

    def __init__(self) -> None:
        self.server: smtplib.SMTP | None = None
        self.connect_error: str | None = None
        self.host = get_setting("smtp_server", "smtp.gmail.com")
        self.port = get_setting("smtp_port", "587")
        self.security = get_setting("smtp_security", "starttls")
        self.username = get_setting("smtp_username", "")
        self.password = get_setting("smtp_password", "")
        self.from_email = get_setting("from_email", "") or self.username
        self.from_name = get_setting("from_name", "Bank of Tina")
        self.from_domain = self.from_email.rpartition("@")[2].lower()
        self.ehlo_name = get_setting("smtp_ehlo_name", "") or self.from_domain

    def __enter__(self) -> Mailer:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _connect(self) -> smtplib.SMTP:
        context = ssl.create_default_context()
        port = int(self.port)
        implicit_tls = self.security == "ssl" or port == 465
        if implicit_tls:
            server: smtplib.SMTP = smtplib.SMTP_SSL(
                self.host, port, local_hostname=self.ehlo_name, timeout=30, context=context
            )
        else:
            server = smtplib.SMTP(self.host, port, local_hostname=self.ehlo_name, timeout=30)
        try:
            if self.security == "starttls" and not implicit_tls:
                server.starttls(context=context)
            server.login(self.username, self.password)
        except Exception:
            server.close()
            raise
        return server

    def _message(
        self, to_email: str, to_name: str, subject: str, html_body: str, headers: dict[str, str] | None = None
    ) -> MIMEMultipart:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = " ".join(subject.splitlines())
        # formataddr quotes names like "Doe, John" and encodes non-ASCII ones.
        msg["From"] = formataddr((self.from_name, self.from_email))
        msg["To"] = formataddr((to_name, to_email))
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain=self.from_domain)
        msg["Auto-Submitted"] = "auto-generated"
        for name, value in (headers or {}).items():
            msg[name] = value
        msg.attach(MIMEText(plain_text(html_body), "plain", "utf-8"))
        msg.attach(MIMEText(html_body, "html", "utf-8"))
        return msg

    def send(
        self, to_email: str, to_name: str, subject: str, html_body: str, headers: dict[str, str] | None = None
    ) -> tuple[bool, str | None]:
        if not self.username or not self.password:
            return False, _("SMTP credentials not configured")
        if self.security not in SMTP_SECURITY_MODES or not self.port.isdigit():
            return False, _("SMTP settings are invalid")
        if (
            "." not in self.from_domain
            or self.from_domain.endswith(".local")
            or self.from_domain in ("example.com", "example.org", "example.net")
        ):
            return False, _("The From address %(address)s is not a real address.", address=self.from_email)
        if self.connect_error:
            return False, self.connect_error
        msg = self._message(to_email, to_name, subject, html_body, headers)
        try:
            if self.server is None:
                self.server = self._connect()
            try:
                self.server.send_message(msg)
            except smtplib.SMTPServerDisconnected:
                # The server may drop an idle connection between messages.
                self.server = self._connect()
                self.server.send_message(msg)
        except (smtplib.SMTPRecipientsRefused, smtplib.SMTPDataError, smtplib.SMTPSenderRefused) as e:
            logger.error("Email failed to %s: %s", to_email, e)
            return False, str(e)
        except Exception as e:
            # Connection-level problem (refused, TLS/certificate, login): give up on the batch.
            logger.error("Email failed to %s: %s", to_email, e)
            self.close()
            self.connect_error = str(e)
            return False, str(e)
        logger.info("Email sent to %s", to_email)
        return True, None

    def close(self) -> None:
        if self.server is not None:
            try:
                self.server.quit()
            except Exception:
                self.server.close()
            self.server = None


def send_single_email(to_email: str, to_name: str, subject: str, html_body: str) -> tuple[bool, str | None]:
    with Mailer() as mailer:
        return mailer.send(to_email, to_name, subject, html_body)


def send_all_emails() -> tuple[int, int, list[str]]:
    if get_setting("email_enabled", "1") != "1":
        return 0, 0, [_("Email sending is disabled in General settings.")]

    all_active_users = db.session.execute(db.select(User).filter_by(is_active=True)).scalars().all()
    opted_in_users = [u for u in all_active_users if u.email_opt_in]
    success, fail = 0, 0
    errors: list[str] = []
    debug = get_setting("email_debug", "0") == "1"
    subject = apply_template(get_tpl("tpl_email_subject"), Date=now_local().strftime("%Y-%m-%d"))

    # Failures are always logged; successes only in debug mode.
    with Mailer() as mailer:
        for user in opted_in_users:
            unsubscribe = unsubscribe_url(user)
            headers = (
                {"List-Unsubscribe": f"<{unsubscribe}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}
                if unsubscribe
                else None
            )
            ok, err = mailer.send(user.email, user.name, subject, build_email_html(user), headers)
            if ok:
                success += 1
                if debug:
                    db.session.add(
                        EmailLog(
                            level="SUCCESS", recipient=f"{user.name} <{user.email}>", message="Email sent successfully"
                        )
                    )
            else:
                fail += 1
                errors.append(f"{user.name} <{user.email}>: {err}")
                db.session.add(
                    EmailLog(level="FAIL", recipient=f"{user.name} <{user.email}>", message=err or "Unknown error")
                )

        admin_id = get_setting("site_admin_id", "")
        if get_setting("admin_summary_email", "0") == "1" and admin_id:
            admin = db.session.get(User, int(admin_id)) if admin_id.isdigit() else None
            if admin:
                summary_users = [u for u in all_active_users if str(u.id) != admin_id]
                summary_subject = apply_template(
                    get_tpl("tpl_admin_subject"), Date=now_local().strftime("%Y-%m-%d"), UserCount=len(summary_users)
                )
                summary_html = build_admin_summary_email(
                    summary_users, include_emails=get_setting("admin_summary_include_emails", "0") == "1"
                )
                ok, err = mailer.send(admin.email, admin.name, summary_subject, summary_html)
                if ok:
                    if debug:
                        db.session.add(
                            EmailLog(
                                level="INFO",
                                recipient=None,
                                message=f"Admin summary sent to {admin.name} <{admin.email}>",
                            )
                        )
                else:
                    fail += 1
                    errors.append(_("Admin summary to %(name)s: %(err)s", name=admin.name, err=err))
                    db.session.add(
                        EmailLog(
                            level="FAIL",
                            recipient=f"{admin.name} <{admin.email}>",
                            message=f"Admin summary failed: {err}",
                        )
                    )

    if debug:
        db.session.add(EmailLog(level="INFO", recipient=None, message=f"Run complete: {success} sent, {fail} failed"))
    db.session.flush()
    prune_log(EmailLog)
    db.session.commit()

    logger.info("Email batch complete: %d sent, %d failed", success, fail)
    return success, fail, errors
