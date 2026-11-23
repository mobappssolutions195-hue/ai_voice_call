import uuid
from datetime import datetime, timezone, time as dtime
from typing import List, Optional, Set
from sqlalchemy.orm import Session

from app.models.campaign import (
    Campaign,
    CampaignContact,
    CampaignStatus,
    ChannelType,
    ContactStatus,
    TenantOptOut,
)
from app.schemas.campaign import CampaignCreate, CampaignTriggerRequest, CampaignTriggerResponse, OptOutRequest
from app.adapters.factory import get_telephony_adapter, get_whatsapp_adapter
from app.core.exceptions import ResourceNotFoundException


class CampaignService:
    @staticmethod
    def create_campaign(
        db: Session,
        organisation_id: str,
        campaign_in: CampaignCreate
    ) -> Campaign:
        channel_val = campaign_in.channel.value if isinstance(campaign_in.channel, ChannelType) else campaign_in.channel

        # Retrieve existing DNC / Opt-Out phones for this organisation
        existing_opt_outs: Set[str] = set(
            row[0] for row in db.query(TenantOptOut.phone_number).filter(
                TenantOptOut.organisation_id == organisation_id
            ).all()
        )

        campaign = Campaign(
            id=str(uuid.uuid4()),
            organisation_id=organisation_id,
            name=campaign_in.name,
            channel=channel_val,
            status=CampaignStatus.DRAFT.value,
            script_template=campaign_in.script_template,
            whatsapp_template_name=campaign_in.whatsapp_template_name or "appointment_reminder",
            calling_hours_start=campaign_in.calling_hours_start,
            calling_hours_end=campaign_in.calling_hours_end,
            timezone=campaign_in.timezone,
            max_retries=campaign_in.max_retries,
            retry_interval_minutes=campaign_in.retry_interval_minutes,
            daily_limit=campaign_in.daily_limit,
            dispatched_today=0,
            total_contacts=len(campaign_in.contacts),
            completed_contacts=0,
            opted_out_contacts=0
        )
        db.add(campaign)
        db.flush()

        opt_out_count = 0
        for c in campaign_in.contacts:
            is_opted_out = c.has_opted_out or (c.phone_number in existing_opt_outs) or (not c.consent_given)
            status_val = ContactStatus.SKIPPED_OPT_OUT.value if is_opted_out else ContactStatus.PENDING.value
            outcome = "Pre-screened: Contact in DNC / Opt-out list." if is_opted_out else None

            if is_opted_out:
                opt_out_count += 1

            contact = CampaignContact(
                id=str(uuid.uuid4()),
                organisation_id=organisation_id,
                campaign_id=campaign.id,
                phone_number=c.phone_number,
                contact_name=c.contact_name,
                email=c.email,
                has_opted_out=is_opted_out,
                consent_given=c.consent_given and not is_opted_out,
                status=status_val,
                retry_count=0,
                outcome_notes=outcome,
                template_parameters=c.template_parameters
            )
            db.add(contact)

        campaign.opted_out_contacts = opt_out_count
        db.commit()
        db.refresh(campaign)
        return campaign

    @staticmethod
    def trigger_campaign(
        db: Session,
        organisation_id: str,
        campaign_id: str,
        req: Optional[CampaignTriggerRequest] = None
    ) -> CampaignTriggerResponse:
        campaign = db.query(Campaign).filter(
            Campaign.id == campaign_id,
            Campaign.organisation_id == organisation_id
        ).first()

        if not campaign:
            raise ResourceNotFoundException("Campaign")

        from app.models.organisation import Organisation
        from app.services.access_guard import check_org_access
        from app.services.usage_service import UsageService

        org = db.query(Organisation).filter(Organisation.id == organisation_id).first()
        if org:
            check_org_access(db, org, "campaigns")
            if campaign.channel == ChannelType.VOICE.value:
                check_org_access(db, org, "voice")
            else:
                check_org_access(db, org, "whatsapp")

        # If campaign is already completed, return existing completed results instead of re-zeroing
        if campaign.status == CampaignStatus.COMPLETED.value:
            dialed = sum(1 for c in campaign.contacts if c.dial_attempts > 0 or c.status in [ContactStatus.ANSWERED.value, ContactStatus.DELIVERED.value, ContactStatus.FAILED.value])
            successful = sum(1 for c in campaign.contacts if c.status in [ContactStatus.ANSWERED.value, ContactStatus.DELIVERED.value])
            opted_out = sum(1 for c in campaign.contacts if c.has_opted_out or c.status in [ContactStatus.SKIPPED_OPT_OUT.value, ContactStatus.OPTED_OUT.value])
            failed = sum(1 for c in campaign.contacts if c.status == ContactStatus.FAILED.value)
            return CampaignTriggerResponse(
                campaign_id=campaign.id,
                status=campaign.status,
                channel=campaign.channel,
                dialed_count=dialed,
                successful_count=successful,
                opted_out_count=opted_out,
                retried_count=0,
                daily_limit_stopped=False,
                outside_hours_stopped=False,
                failed_count=failed
            )

        try:
            from zoneinfo import ZoneInfo
        except ImportError:
            from backports.zoneinfo import ZoneInfo
        from app.models.organisation import Organisation
        from app.core.config import settings

        org = db.query(Organisation).filter(Organisation.id == organisation_id).first()
        org_tz_str = (org.timezone if (org and getattr(org, "timezone", None)) else None) or campaign.timezone or settings.DEFAULT_TIMEZONE
        try:
            org_tz = ZoneInfo(org_tz_str)
        except Exception:
            org_tz = ZoneInfo("Asia/Kolkata")

        now = datetime.now(timezone.utc)
        now_org = datetime.now(org_tz)
        req = req or CampaignTriggerRequest()

        # 1. Calling Hours Compliance Check (evaluated in Organisation's timezone)
        if not req.force_dispatch:
            try:
                start_h, start_m = map(int, campaign.calling_hours_start.split(":"))
                end_h, end_m = map(int, campaign.calling_hours_end.split(":"))
                now_time = now_org.time()
                allowed_start = dtime(start_h, start_m)
                allowed_end = dtime(end_h, end_m)

                if not (allowed_start <= now_time <= allowed_end):
                    campaign.status = CampaignStatus.OUTSIDE_HOURS.value
                    db.commit()
                    return CampaignTriggerResponse(
                        campaign_id=campaign.id,
                        status=campaign.status,
                        channel=campaign.channel,
                        dialed_count=0,
                        successful_count=0,
                        opted_out_count=0,
                        retried_count=0,
                        daily_limit_stopped=False,
                        outside_hours_stopped=True,
                        failed_count=0
                    )
            except Exception:
                pass  # Fall back to execute if parsing fails

        campaign.status = CampaignStatus.RUNNING.value
        db.commit()

        # Pull tenant opt-outs
        tenant_dnc_phones: Set[str] = set(
            row[0] for row in db.query(TenantOptOut.phone_number).filter(
                TenantOptOut.organisation_id == organisation_id
            ).all()
        )

        telephony = get_telephony_adapter()
        whatsapp = get_whatsapp_adapter()

        dialed = 0
        successful = 0
        opted_out = 0
        retried = 0
        failed = 0
        daily_limit_stopped = False

        for contact in campaign.contacts:
            # Skip contacts that are already completed
            if contact.status in [ContactStatus.ANSWERED.value, ContactStatus.DELIVERED.value, ContactStatus.FAILED.value]:
                continue

            # 2. OPT-OUT / CONSENT ENFORCEMENT: Never contact opted-out numbers!
            if contact.has_opted_out or (not contact.consent_given) or (contact.phone_number in tenant_dnc_phones):
                contact.has_opted_out = True
                contact.consent_given = False
                contact.status = ContactStatus.SKIPPED_OPT_OUT.value
                contact.outcome_notes = "Skipped: Opt-out / DNC flag enforced."
                opted_out += 1
                continue

            # 3. DAILY LIMIT ENFORCEMENT
            if campaign.dispatched_today >= campaign.daily_limit:
                contact.status = ContactStatus.DAILY_LIMIT_REACHED.value
                contact.outcome_notes = f"Deferred: Campaign daily limit of {campaign.daily_limit} reached."
                daily_limit_stopped = True
                continue

            # 4. Check for simulated failure / busy signal (to verify retry rules)
            is_simulated_fail = (req.simulate_failure_phone == contact.phone_number)
            if is_simulated_fail:
                contact.last_attempt_at = now
                campaign.dispatched_today += 1
                dialed += 1
                contact.retry_count += 1

                if contact.retry_count < campaign.max_retries:
                    contact.status = ContactStatus.RETRY_SCHEDULED.value
                    contact.outcome_notes = f"Attempt {contact.retry_count} failed (busy/no answer); retry scheduled in {campaign.retry_interval_minutes}m."
                    retried += 1
                else:
                    contact.status = ContactStatus.FAILED.value
                    contact.outcome_notes = f"Max retries ({campaign.max_retries}) exceeded."
                    failed += 1
                continue

            # 5. EXECUTE DISPATCH
            dialed += 1
            campaign.dispatched_today += 1
            contact.last_attempt_at = now

            if campaign.channel == ChannelType.VOICE.value:
                state = telephony.initiate_call("+18005550199", contact.phone_number)
                contact.call_sid = state.call_sid
                contact.status = ContactStatus.ANSWERED.value
                contact.outcome_notes = f"AI Voice completed. SID: {state.call_sid}. Recording: {state.recording_url}"
                successful += 1
                UsageService.record_usage(db, organisation_id, "campaigns", 1.0, "messages", campaign.id)
                UsageService.record_usage(db, organisation_id, "voice", 1.0, "minutes", campaign.id)

            else:
                params = contact.template_parameters or {
                    "customer_name": contact.contact_name,
                    "service_name": "Scheduled Service",
                    "appointment_date": "Tomorrow at 10:00 AM"
                }
                template_name = campaign.whatsapp_template_name or "appointment_reminder"
                msg_res = whatsapp.send_template(
                    to_phone=contact.phone_number,
                    template_name=template_name,
                    parameters=params,
                    organisation_id=organisation_id
                )

                if msg_res.status == "opted_out":
                    contact.status = ContactStatus.OPTED_OUT.value
                    contact.has_opted_out = True
                    contact.outcome_notes = "Recipient opted out during template delivery."
                    opted_out += 1
                    # Persist to tenant DNC
                    CampaignService.register_opt_out(
                        db=db,
                        organisation_id=organisation_id,
                        req=OptOutRequest(phone_number=contact.phone_number, reason="WhatsApp message opt-out")
                    )
                else:
                    contact.message_id = msg_res.message_id
                    contact.status = ContactStatus.DELIVERED.value
                    contact.outcome_notes = f"WhatsApp template '{template_name}' delivered. Message ID: {msg_res.message_id}"
                    successful += 1
                    UsageService.record_usage(db, organisation_id, "campaigns", 1.0, "messages", campaign.id)
                    UsageService.record_usage(db, organisation_id, "whatsapp", 1.0, "messages", campaign.id)

        # Finalize campaign counts and state
        campaign.completed_contacts = sum(
            1 for c in campaign.contacts
            if c.status in [ContactStatus.ANSWERED.value, ContactStatus.DELIVERED.value, ContactStatus.FAILED.value, ContactStatus.SKIPPED_OPT_OUT.value, ContactStatus.OPTED_OUT.value]
        )
        campaign.opted_out_contacts = sum(
            1 for c in campaign.contacts
            if c.has_opted_out or c.status in [ContactStatus.SKIPPED_OPT_OUT.value, ContactStatus.OPTED_OUT.value]
        )

        all_processed = all(
            c.status not in [ContactStatus.PENDING.value, ContactStatus.RETRY_SCHEDULED.value]
            for c in campaign.contacts
        )
        campaign.status = CampaignStatus.COMPLETED.value if all_processed else CampaignStatus.PAUSED.value
        db.commit()

        return CampaignTriggerResponse(
            campaign_id=campaign.id,
            status=campaign.status,
            channel=campaign.channel,
            dialed_count=dialed,
            successful_count=successful,
            opted_out_count=opted_out,
            retried_count=retried,
            daily_limit_stopped=daily_limit_stopped,
            outside_hours_stopped=False,
            failed_count=failed
        )

    @staticmethod
    def register_opt_out(
        db: Session,
        organisation_id: str,
        req: OptOutRequest
    ) -> TenantOptOut:
        """
        Registers a phone number in the Tenant DNC / Opt-Out Registry.
        Immediately updates any existing contacts with that number to has_opted_out = True.
        """
        existing = db.query(TenantOptOut).filter(
            TenantOptOut.organisation_id == organisation_id,
            TenantOptOut.phone_number == req.phone_number
        ).first()

        if not existing:
            opt_out = TenantOptOut(
                id=str(uuid.uuid4()),
                organisation_id=organisation_id,
                phone_number=req.phone_number,
                reason=req.reason
            )
            db.add(opt_out)
        else:
            opt_out = existing

        # Retroactively mark any matching contacts
        contacts = db.query(CampaignContact).filter(
            CampaignContact.organisation_id == organisation_id,
            CampaignContact.phone_number == req.phone_number
        ).all()

        for c in contacts:
            c.has_opted_out = True
            c.consent_given = False
            if c.status == ContactStatus.PENDING.value:
                c.status = ContactStatus.SKIPPED_OPT_OUT.value
                c.outcome_notes = f"Opt-out registered: {req.reason}"

        db.commit()
        return opt_out

    @staticmethod
    def list_campaigns(db: Session, organisation_id: str) -> List[Campaign]:
        return db.query(Campaign).filter(
            Campaign.organisation_id == organisation_id
        ).order_by(Campaign.created_at.desc()).all()
