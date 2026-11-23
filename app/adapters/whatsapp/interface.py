from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from pydantic import BaseModel


class WhatsAppMessageResult(BaseModel):
    message_id: str
    recipient_phone: str
    status: str  # sent, delivered, failed, opted_out
    error_message: Optional[str] = None


class WhatsAppAdapter(ABC):
    @abstractmethod
    def send_text(self, to_phone: str, text: str, organisation_id: str) -> WhatsAppMessageResult:
        """Send 1:1 conversational text message within the 24-hour service window."""
        pass

    @abstractmethod
    def send_template(
        self,
        to_phone: str,
        template_name: str,
        parameters: Dict[str, Any],
        organisation_id: str
    ) -> WhatsAppMessageResult:
        """Send pre-approved business template message (for outbound campaigns)."""
        pass

