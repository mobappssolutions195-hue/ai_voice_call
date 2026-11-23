from typing import Dict, Any
from app.adapters.whatsapp.interface import WhatsAppAdapter, WhatsAppMessageResult
from app.adapters.whatsapp.mock import MockWhatsAppAdapter


class CloudAPIWhatsAppAdapter(WhatsAppAdapter):
    """Meta WhatsApp Cloud API connector stub."""
    def __init__(self, access_token: str = "", phone_number_id: str = ""):
        self.access_token = access_token
        self.phone_number_id = phone_number_id
        self._mock = MockWhatsAppAdapter()

    def send_text(self, to_phone: str, text: str, organisation_id: str) -> WhatsAppMessageResult:
        return self._mock.send_text(to_phone, text, organisation_id)

    def send_template(
        self,
        to_phone: str,
        template_name: str,
        parameters: Dict[str, Any],
        organisation_id: str
    ) -> WhatsAppMessageResult:
        return self._mock.send_template(to_phone, template_name, parameters, organisation_id)

