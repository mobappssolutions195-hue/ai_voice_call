import uuid
from typing import Dict, Any
from app.adapters.whatsapp.interface import WhatsAppAdapter, WhatsAppMessageResult


class MockWhatsAppAdapter(WhatsAppAdapter):
    """Mock WhatsApp Adapter simulating Meta Cloud API behavior and opt-out registry."""
    def __init__(self):
        self._sent_messages = []
        self._opt_outs = {"+15550000000", "+19999999999"}

    def send_text(self, to_phone: str, text: str, organisation_id: str) -> WhatsAppMessageResult:
        if to_phone in self._opt_outs:
            return WhatsAppMessageResult(
                message_id=f"wamid.{uuid.uuid4().hex[:12]}",
                recipient_phone=to_phone,
                status="opted_out",
                error_message="User has opted out of WhatsApp communications."
            )
        msg_id = f"wamid.{uuid.uuid4().hex[:12]}"
        self._sent_messages.append({"id": msg_id, "to": to_phone, "text": text, "org": organisation_id})
        return WhatsAppMessageResult(
            message_id=msg_id,
            recipient_phone=to_phone,
            status="delivered"
        )

    def send_template(
        self,
        to_phone: str,
        template_name: str,
        parameters: Dict[str, Any],
        organisation_id: str
    ) -> WhatsAppMessageResult:
        if to_phone in self._opt_outs:
            return WhatsAppMessageResult(
                message_id=f"wamid.{uuid.uuid4().hex[:12]}",
                recipient_phone=to_phone,
                status="opted_out",
                error_message="User has opted out of WhatsApp communications."
            )
        msg_id = f"wamid.{uuid.uuid4().hex[:12]}"
        self._sent_messages.append({"id": msg_id, "to": to_phone, "template": template_name, "params": parameters, "org": organisation_id})
        return WhatsAppMessageResult(
            message_id=msg_id,
            recipient_phone=to_phone,
            status="delivered"
        )

