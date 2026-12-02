"""Multi-Channel Notification Dispatcher.
Dispatches booking confirmations and informational follow-ups across:
1. SMS (via Twilio REST API)
2. WhatsApp (via Twilio WhatsApp Messaging API)
3. Email / Gmail (via SMTP with SSL/TLS support)
"""

from __future__ import annotations
import os
import smtplib
import asyncio
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from typing import Dict, Any, Optional
from dotenv import load_dotenv

load_dotenv()

try:
    from twilio.rest import Client as TwilioRestClient
    HAS_TWILIO = True
except ImportError:
    HAS_TWILIO = False


class NotificationDispatcher:
    """Manages outgoing SMS, WhatsApp, and Email notifications to leads."""

    @classmethod
    def get_twilio_client(cls) -> Optional[TwilioRestClient]:
        sid = os.getenv("TWILIO_ACCOUNT_SID")
        token = os.getenv("TWILIO_AUTH_TOKEN")
        if HAS_TWILIO and sid and token:
            try:
                return TwilioRestClient(sid, token)
            except Exception as e:
                print(f"[Notification] Twilio client init error: {e}")
        return None

    @classmethod
    async def send_sms(cls, to_phone: str, message: str) -> Dict[str, Any]:
        """Dispatches an SMS notification to the lead's mobile phone."""
        client = cls.get_twilio_client()
        from_phone = os.getenv("TWILIO_PHONE_NUMBER")

        if not client or not from_phone:
            print(f"[Notification SMS Mock] To: {to_phone} | Msg: {message}")
            return {"channel": "sms", "status": "simulated", "to": to_phone, "message": message}

        try:
            msg = await asyncio.to_thread(
                client.messages.create,
                to=to_phone,
                from_=from_phone,
                body=message,
            )
            print(f"[Notification SMS] Successfully sent to {to_phone} (SID: {msg.sid})")
            return {"channel": "sms", "status": "sent", "sid": msg.sid, "to": to_phone}
        except Exception as e:
            print(f"[Notification SMS Warning] Failed to send SMS to {to_phone}: {e}")
            return {"channel": "sms", "status": "failed", "error": str(e), "to": to_phone}

    @classmethod
    async def send_whatsapp(cls, to_phone: str, message: str) -> Dict[str, Any]:
        """Dispatches a WhatsApp message using Twilio WhatsApp API."""
        client = cls.get_twilio_client()
        from_wa = os.getenv("TWILIO_WHATSAPP_NUMBER", "whatsapp:+14155238886")

        # Normalize to E.164 with whatsapp: prefix
        clean_target = to_phone if to_phone.startswith("whatsapp:") else f"whatsapp:{to_phone}"

        if not client:
            print(f"[Notification WhatsApp Mock] To: {clean_target} | Msg: {message}")
            return {"channel": "whatsapp", "status": "simulated", "to": clean_target, "message": message}

        try:
            msg = await asyncio.to_thread(
                client.messages.create,
                to=clean_target,
                from_=from_wa,
                body=message,
            )
            print(f"[Notification WhatsApp] Sent to {clean_target} (SID: {msg.sid})")
            return {"channel": "whatsapp", "status": "sent", "sid": msg.sid, "to": clean_target}
        except Exception as e:
            print(f"[Notification WhatsApp Warning] Twilio WhatsApp notice: {e}")
            return {"channel": "whatsapp", "status": "logged_to_dispatch", "error": str(e), "to": clean_target}

    @classmethod
    async def send_email(
        cls,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Dispatches an email via Gmail SMTP or standard SMTP server."""
        smtp_user = os.getenv("GMAIL_USER") or os.getenv("SMTP_USER")
        smtp_password = os.getenv("GMAIL_APP_PASSWORD") or os.getenv("SMTP_PASSWORD")
        smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
        smtp_port = int(os.getenv("SMTP_PORT", "587"))

        if not smtp_user or not smtp_password:
            print(f"[Notification Email Mock] To: {to_email} | Subject: {subject}")
            return {
                "channel": "email",
                "status": "simulated",
                "to": to_email,
                "subject": subject,
                "notice": "Configure GMAIL_USER and GMAIL_APP_PASSWORD in .env for live SMTP delivery",
            }

        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = f"Pusan IT Services <{smtp_user}>"
            msg["To"] = to_email

            if text_body:
                msg.attach(MIMEText(text_body, "plain"))
            msg.attach(MIMEText(html_body, "html"))

            def _send():
                with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
                    server.starttls()
                    server.login(smtp_user, smtp_password)
                    server.send_message(msg)

            await asyncio.to_thread(_send)
            print(f"[Notification Email] Sent email to {to_email} successfully.")
            return {"channel": "email", "status": "sent", "to": to_email}
        except Exception as e:
            print(f"[Notification Email Warning] Failed to send email to {to_email}: {e}")
            return {"channel": "email", "status": "failed", "error": str(e), "to": to_email}

    @classmethod
    async def dispatch_booking_confirmation(
        cls,
        lead_name: str,
        phone_number: str,
        booked_slot: str,
        meeting_link: str,
        email: Optional[str] = None,
        org_name: str = "Pusan IT Services",
    ) -> Dict[str, Any]:
        """Broadcasts confirmed meeting details across SMS, WhatsApp, and Email."""
        sms_body = (
            f"Hi {lead_name}, your consultation demo with {org_name} is confirmed for {booked_slot}!\n"
            f"Calendar Meeting Link: {meeting_link}\n"
            f"Looking forward to talking with you!"
        )

        whatsapp_body = (
            f"📅 *Meeting Confirmed - {org_name}*\n\n"
            f"Hi {lead_name},\n"
            f"Your 10-minute digital consultation demo has been reserved for:\n"
            f"⏰ *{booked_slot}*\n\n"
            f"🔗 *Meeting Link*: {meeting_link}\n\n"
            f"We will review custom websites and CRM modules to scale your sales. See you then!"
        )

        email_to = email or f"{lead_name.lower().replace(' ', '')}@example.com"
        email_subject = f"Confirmed: {org_name} 10-Minute Consultation ({booked_slot})"
        email_html = f"""
        <div style="font-family: Arial, sans-serif; max-width: 580px; margin: 0 auto; padding: 20px; border: 1px solid #e2e8f0; border-radius: 10px;">
            <h2 style="color: #2563eb;">Your Consultation is Confirmed!</h2>
            <p>Hi <b>{lead_name}</b>,</p>
            <p>Thank you for taking our call. Your live demo session with <b>{org_name}</b> is locked in:</p>
            <div style="background: #f8fafc; border-left: 4px solid #2563eb; padding: 14px 18px; margin: 20px 0;">
                <p style="margin: 0; font-size: 16px;"><b>Date & Time:</b> {booked_slot}</p>
                <p style="margin: 8px 0 0 0; font-size: 14px;"><b>Platform:</b> Screen Share Consultation</p>
            </div>
            <p style="margin-top: 24px;">
                <a href="{meeting_link}" style="background: #2563eb; color: #ffffff; padding: 12px 24px; border-radius: 6px; text-decoration: none; font-weight: bold; display: inline-block;">
                    View or Manage Meeting in Calendly
                </a>
            </p>
            <hr style="border: 0; border-top: 1px solid #e2e8f0; margin: 30px 0;">
            <p style="color: #64748b; font-size: 12px;">Pusan IT Services • Custom Websites, Landing Pages & CRM Solutions</p>
        </div>
        """

        # Dispatch in parallel across all 3 channels
        results = await asyncio.gather(
            cls.send_sms(to_phone=phone_number, message=sms_body),
            cls.send_whatsapp(to_phone=phone_number, message=whatsapp_body),
            cls.send_email(to_email=email_to, subject=email_subject, html_body=email_html),
            return_exceptions=True,
        )

        return {
            "sms": results[0] if not isinstance(results[0], Exception) else {"error": str(results[0])},
            "whatsapp": results[1] if not isinstance(results[1], Exception) else {"error": str(results[1])},
            "email": results[2] if not isinstance(results[2], Exception) else {"error": str(results[2])},
        }

    @classmethod
    async def dispatch_materials_link(
        cls,
        lead_name: str,
        phone_number: str,
        email: Optional[str] = None,
        org_name: str = "Pusan IT Services",
    ) -> Dict[str, Any]:
        """Sends portfolio and Calendly booking links when customer requests WhatsApp or Email follow-up."""
        meeting_link = "https://calendly.com/kamalkumar-doddi/new-meeting"
        msg = (
            f"Hi {lead_name}, here are the requested details from {org_name}:\n\n"
            f"We build custom websites and CRM dashboards to help track sales and boost team productivity.\n"
            f"Browse our demo & pick any open slot here: {meeting_link}"
        )
        sms_res = await cls.send_sms(phone_number, msg)
        wa_res = await cls.send_whatsapp(phone_number, msg)
        return {"sms": sms_res, "whatsapp": wa_res}
