from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.organisation import Organisation, OrganisationStatus
from app.models.call import CallSession, CallStatus
from app.models.billing import BillingRecord


def check_org_access(db: Session, org: Organisation, channel: str) -> None:
    """
    Central Access Guard for All Services and Channels:
    Raises HTTP 403 or 429 when:
    1. Organisation is suspended or inactive (403).
    2. Channel is not in enabled_channels (403).
    3. Billing status is unpaid / overdue / suspended_for_nonpayment and policy is 'block' (403).
    4. Limit is exhausted (calls concurrency, minutes, chat messages, WhatsApp, campaigns)
       and policy is 'block' (429 for voice concurrency/quota, 403 for channel message limits).
    """
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organisation not found."
        )

    # 1. Suspended / Inactive Check
    if not org.is_active or org.status == OrganisationStatus.SUSPENDED.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Organisation '{org.name}' is currently suspended or inactive. Access blocked."
        )

    # 2. Enabled Channels Check
    enabled_channels = getattr(org, "enabled_channels", None) or ["voice", "chat", "whatsapp", "campaigns"]
    channel_clean = channel.lower().strip()
    if channel_clean not in enabled_channels:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Service '{channel}' is not enabled for organisation '{org.name}'."
        )

    policy = (getattr(org, "usage_overage_policy", "block") or "block").lower().strip()

    # 3. Billing Status Check
    billing_status = getattr(org, "billing_status", None)
    if not billing_status:
        latest_bill = db.query(BillingRecord).filter(
            BillingRecord.organisation_id == org.id
        ).order_by(BillingRecord.created_at.desc()).first()
        billing_status = latest_bill.payment_status if latest_bill else "good_standing"

    billing_status = str(billing_status).lower().strip()
    if billing_status in ["overdue", "unpaid", "suspended_for_nonpayment"]:
        if policy == "block":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Organisation '{org.name}' has billing status '{billing_status}'. Access blocked."
            )

    # 4. Quotas and Usage Limits Check (when policy is 'block')
    if policy == "block":
        if channel_clean == "voice":
            # Concurrent calls capacity
            active_calls = db.query(CallSession).filter(
                CallSession.organisation_id == org.id,
                CallSession.status.in_([CallStatus.IN_PROGRESS.value, CallStatus.RINGING.value, CallStatus.QUEUED.value])
            ).count()
            max_calls = org.max_concurrent_calls or (org.limits or {}).get("max_concurrent_calls", 10)
            if active_calls >= max_calls:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Maximum concurrent calls limit ({max_calls}) reached for organisation. Please try again later."
                )

            # AI minutes quota
            quota = org.ai_minutes_quota or (org.limits or {}).get("ai_minutes_quota", 5000)
            used = org.ai_minutes_used or 0
            if quota > 0 and used >= quota:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"AI minutes quota ({quota} mins) exceeded for organisation. Please upgrade your plan."
                )

        elif channel_clean == "chat":
            limit = getattr(org, "monthly_chat_messages_limit", 10000) or 10000
            used = getattr(org, "chat_messages_used", 0) or 0
            if limit > 0 and used >= limit:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Monthly chat messages limit ({limit}) exceeded for organisation '{org.name}'."
                )

        elif channel_clean == "whatsapp":
            limit = getattr(org, "monthly_whatsapp_limit", 5000) or 5000
            used = getattr(org, "whatsapp_messages_used", 0) or 0
            if limit > 0 and used >= limit:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Monthly WhatsApp messages limit ({limit}) exceeded for organisation '{org.name}'."
                )

        elif channel_clean == "campaigns":
            limit = getattr(org, "monthly_campaign_messages_limit", 5000) or 5000
            used = getattr(org, "campaign_messages_used", 0) or 0
            if limit > 0 and used >= limit:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Monthly campaign messages limit ({limit}) exceeded for organisation '{org.name}'."
                )

