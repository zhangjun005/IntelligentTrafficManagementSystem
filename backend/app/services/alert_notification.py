"""
告警通知服务 (2026-07-21)

支持 Webhook（钉钉/飞书/企微）和邮件两种渠道。
未配置渠道时仅记录日志，不崩溃。
"""
import logging
import smtplib
import json
import hashlib
import hmac
import time
import asyncio
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional, List, Dict, Any

from app.core.config import settings

logger = logging.getLogger(__name__)


def _sign(secret: str) -> str:
    """计算钉钉/企微签名"""
    timestamp = str(int(time.time() * 1000))
    sign_str = timestamp + "\n" + secret
    sign = hmac.new(
        sign_str.encode("utf-8"),
        digestmod=hashlib.sha256
    ).hexdigest()
    return timestamp, sign


async def _send_webhook(
    url: str,
    secret: str,
    payload: Dict[str, Any],
) -> bool:
    """通过 HTTP POST 发送 Webhook 消息"""
    headers = {"Content-Type": "application/json"}
    body = {"msgtype": "text", "text": {"content": payload.get("content", str(payload))}}

    if secret:
        timestamp, sign = _sign(secret)
        body["sign"] = sign
        headers["timestamp"] = timestamp

    try:
        import aiohttp
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=body, headers=headers, timeout=10) as resp:
                result = await resp.json()
                if resp.status == 200 and result.get("errcode", 1) == 0:
                    logger.info("[Alert] Webhook 发送成功")
                    return True
                logger.warning("[Alert] Webhook 返回错误: %s", result)
                return False
    except Exception as e:
        logger.warning("[Alert] Webhook 发送失败: %s", e)
        return False


async def _send_email(
    subject: str,
    body: str,
    to_addrs: List[str],
) -> bool:
    """发送邮件"""
    if not settings.ALERT_EMAIL_SMTP_HOST or not to_addrs:
        return False
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = settings.ALERT_EMAIL_FROM or "alert@traffic-system"
        msg["To"] = ", ".join(to_addrs)
        msg.attach(MIMEText(body, "plain", "utf-8"))

        def _sync_send():
            with smtplib.SMTP(settings.ALERT_EMAIL_SMTP_HOST, settings.ALERT_EMAIL_SMTP_PORT) as server:
                server.starttls()
                server.sendmail(msg["From"], to_addrs, msg.as_string())

        await asyncio.to_thread(_sync_send)
        logger.info("[Alert] 邮件发送成功: %s", to_addrs)
        return True
    except Exception as e:
        logger.warning("[Alert] 邮件发送失败: %s", e)
        return False


def build_alert_content(
    alert_type: str,
    severity: str,
    message: str,
    location: Optional[str],
) -> str:
    """构建告警文本内容"""
    icon = {"info": "ℹ️", "warning": "⚠️", "critical": "🚨"}.get(severity, "📢")
    parts = [
        f"{icon} [{severity.upper()}] {alert_type}",
        f"消息: {message}",
    ]
    if location:
        parts.append(f"位置: {location}")
    return "\n".join(parts)


async def send_alert_notification(
    alert_type: str,
    severity: str,
    message: str,
    location: Optional[str] = None,
    recipients: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    发送告警通知。

    渠道优先级: Webhook > 邮件。
    未配置渠道时仅记录日志，返回 success=True（不阻塞业务流程）。
    """
    content = build_alert_content(alert_type, severity, message, location)

    results: Dict[str, Any] = {"webhook": None, "email": None}
    any_sent = False

    # 1. Webhook
    if settings.ALERT_WEBHOOK_URL:
        results["webhook"] = await _send_webhook(
            settings.ALERT_WEBHOOK_URL,
            settings.ALERT_WEBHOOK_SECRET,
            {"content": content},
        )
        if results["webhook"]:
            any_sent = True
    else:
        logger.info("[Alert] 未配置 ALERT_WEBHOOK_URL，仅记录日志: %s", content)

    # 2. 邮件
    if settings.ALERT_EMAIL_ENABLED and settings.ALERT_EMAIL_TO:
        to_list = recipients or settings.ALERT_EMAIL_TO.split(",")
        results["email"] = await _send_email(
            subject=f"[Traffic Alert] {severity.upper()} - {alert_type}",
            body=content,
            to_addrs=[a.strip() for a in to_list if a.strip()],
        )
        if results["email"]:
            any_sent = True

    if not any_sent:
        logger.warning("[Alert] 所有渠道均未配置或发送失败，记录日志: %s", content)

    return {
        "success": any_sent or not (settings.ALERT_WEBHOOK_URL or settings.ALERT_EMAIL_ENABLED),
        "channels": results,
        "content_preview": content[:80],
    }
