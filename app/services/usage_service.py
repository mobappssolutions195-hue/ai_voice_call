import uuid
from typing import Optional
from sqlalchemy.orm import Session
from app.models.organisation import Organisation
from app.models.usage import UsageEvent
from app.models.alert import OrganisationAlert


class UsageService:
    @staticmethod
    def record_usage(
        db: Session,
        organisation_id: str,
        channel: str,
        quantity: float = 1.0,
        unit: str = "messages",
        reference_id: Optional[str] = None
    ) -> UsageEvent:
        """
        Persists a UsageEvent row in the database and updates organisation's used counters.
        Evaluates 80% and 100% alert thresholds, persisting alerts once per threshold.
        """
        event = UsageEvent(
            id=str(uuid.uuid4()),
            organisation_id=organisation_id,
            channel=channel,
            quantity=float(quantity),
            unit=unit,
            reference_id=reference_id
        )
        db.add(event)

        org = db.query(Organisation).filter(Organisation.id == organisation_id).first()
        if not org:
            db.commit()
            return event

        channel_clean = channel.lower().strip()
        used = 0
        limit = 0

        if channel_clean == "voice" or unit == "minutes":
            org.ai_minutes_used = (org.ai_minutes_used or 0) + int(quantity)
            used = org.ai_minutes_used
            limit = org.ai_minutes_quota
        elif channel_clean == "chat":
            org.chat_messages_used = (org.chat_messages_used or 0) + int(quantity)
            used = org.chat_messages_used
            limit = org.monthly_chat_messages_limit
        elif channel_clean == "whatsapp":
            org.whatsapp_messages_used = (org.whatsapp_messages_used or 0) + int(quantity)
            used = org.whatsapp_messages_used
            limit = org.monthly_whatsapp_limit
        elif channel_clean == "campaigns":
            org.campaign_messages_used = (org.campaign_messages_used or 0) + int(quantity)
            used = org.campaign_messages_used
            limit = org.monthly_campaign_messages_limit

        # ── Threshold Alerts (80% and 100%) ──────────────────────────────────
        if limit > 0 and used > 0:
            pct = (used / limit) * 100.0
            if pct >= 100.0:
                exists_100 = db.query(OrganisationAlert).filter(
                    OrganisationAlert.organisation_id == org.id,
                    OrganisationAlert.channel == channel_clean,
                    OrganisationAlert.threshold_percent == 100
                ).first()
                if not exists_100:
                    alert_100 = OrganisationAlert(
                        id=str(uuid.uuid4()),
                        organisation_id=org.id,
                        channel=channel_clean,
                        threshold_percent=100,
                        current_usage=float(used),
                        limit_value=float(limit),
                        message=f"{channel_clean.capitalize()} usage reached 100% quota ({used}/{limit} {unit})."
                    )
                    db.add(alert_100)
            elif pct >= 80.0:
                exists_80 = db.query(OrganisationAlert).filter(
                    OrganisationAlert.organisation_id == org.id,
                    OrganisationAlert.channel == channel_clean,
                    OrganisationAlert.threshold_percent == 80
                ).first()
                if not exists_80:
                    alert_80 = OrganisationAlert(
                        id=str(uuid.uuid4()),
                        organisation_id=org.id,
                        channel=channel_clean,
                        threshold_percent=80,
                        current_usage=float(used),
                        limit_value=float(limit),
                        message=f"{channel_clean.capitalize()} usage crossed 80% threshold ({used}/{limit} {unit})."
                    )
                    db.add(alert_80)

        db.commit()
        db.refresh(event)
        return event

