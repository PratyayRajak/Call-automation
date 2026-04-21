"""
automation/email_trigger.py
-----------------------------
Post-call automation for high-intent leads (score >= 70).

Since no SendGrid key is configured, this prints a detailed Slack-style
console alert. The structure is ready to swap in SendGrid or Gmail API
by uncommenting the relevant section.

HOT LEAD trigger:
  lead_score >= 70 → print alert + (optionally) send email
"""

import asyncio
import os
from datetime import datetime, timezone
from typing import Optional


# ── Optional: SendGrid email sending (uncomment when key is available) ──
# from sendgrid import SendGridAPIClient
# from sendgrid.mail import Mail


async def send_hot_lead_alert(
    phone_number: str,
    lead_score: int,
    result: dict,
) -> None:
    """
    Fires a hot-lead alert for a high-intent student.
    Currently prints a detailed Slack-style console message.
    Extend this to send actual emails when SendGrid/Gmail is configured.
    """
    counsellor_email = os.getenv("COUNSELLOR_EMAIL", "counsellor@ambitio.club")
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    profile = result.get("extracted_profile", {})
    summary = result.get("call_summary", "No summary available.")
    action  = result.get("recommended_action", "")

    # ── Console alert (always runs) ──
    print("\n" + "="*60)
    print(f"🔥 HOT LEAD ALERT — {timestamp}")
    print("="*60)
    print(f"📱 Phone:    {phone_number}")
    print(f"⭐ Score:    {lead_score}/100")
    print(f"🎯 Action:   {action}")
    print(f"📋 Program:  {profile.get('program', 'unknown')}")
    print(f"🌍 Country:  {profile.get('country', 'unknown')}")
    print(f"📅 Timeline: {profile.get('timeline', 'unknown')}")
    print(f"📝 Score:    {profile.get('test_score', 'unknown')}")
    print(f"💰 Budget:   {profile.get('budget', 'unknown')}")
    print(f"📖 Summary:  {summary}")
    print(f"📧 Would email: {counsellor_email}")
    print("="*60 + "\n")

    # ── SendGrid email (uncomment when SENDGRID_API_KEY is set) ──
    # sendgrid_key = os.getenv("SENDGRID_API_KEY", "")
    # if sendgrid_key:
    #     await _send_via_sendgrid(
    #         sendgrid_key, counsellor_email, phone_number,
    #         lead_score, profile, summary, action
    #     )


# async def _send_via_sendgrid(api_key, to_email, phone, score, profile, summary, action):
#     """Actual SendGrid email sender — activate when key is available."""
#     subject = f"🔥 Hot Lead: {phone} — Score {score}/100"
#     body_html = f"""
#     <h2>Hot Lead Alert — Ambitio Admissions</h2>
#     <p><strong>Phone:</strong> {phone}</p>
#     <p><strong>Lead Score:</strong> {score}/100</p>
#     <p><strong>Recommended Action:</strong> {action}</p>
#     <h3>Student Profile</h3>
#     <ul>
#       <li>Program: {profile.get('program', 'unknown')}</li>
#       <li>Country: {profile.get('country', 'unknown')}</li>
#       <li>Timeline: {profile.get('timeline', 'unknown')}</li>
#       <li>Test Score: {profile.get('test_score', 'unknown')}</li>
#       <li>Budget: {profile.get('budget', 'unknown')}</li>
#     </ul>
#     <h3>Call Summary</h3>
#     <p>{summary}</p>
#     """
#     try:
#         sg = SendGridAPIClient(api_key)
#         message = Mail(
#             from_email="noreply@ambitio.club",
#             to_emails=to_email,
#             subject=subject,
#             html_content=body_html,
#         )
#         await asyncio.to_thread(sg.send, message)
#         print(f"[Email] Sent hot lead alert to {to_email}")
#     except Exception as e:
#         print(f"[Email] SendGrid error: {e}")
