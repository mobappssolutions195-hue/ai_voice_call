from app.core.config import settings
from app.adapters.llm.interface import LLMAdapter
from app.adapters.llm.mock import MockLLMAdapter
from app.adapters.llm.openai import OpenAILLMAdapter
from app.adapters.telephony.interface import TelephonyAdapter
from app.adapters.telephony.mock import MockTelephonyAdapter
from app.adapters.telephony.twilio import TwilioTelephonyAdapter
from app.adapters.whatsapp.interface import WhatsAppAdapter
from app.adapters.whatsapp.mock import MockWhatsAppAdapter
from app.adapters.whatsapp.cloud_api import CloudAPIWhatsAppAdapter

_llm_instance = None
_telephony_instance = None
_whatsapp_instance = None


def get_llm_adapter() -> LLMAdapter:
    global _llm_instance
    if _llm_instance is None:
        if settings.LLM_ADAPTER.lower() == "openai":
            _llm_instance = OpenAILLMAdapter()
        else:
            _llm_instance = MockLLMAdapter()
    return _llm_instance


def get_telephony_adapter() -> TelephonyAdapter:
    global _telephony_instance
    if _telephony_instance is None:
        if settings.TELEPHONY_ADAPTER.lower() == "twilio":
            _telephony_instance = TwilioTelephonyAdapter()
        else:
            _telephony_instance = MockTelephonyAdapter()
    return _telephony_instance


def get_whatsapp_adapter() -> WhatsAppAdapter:
    global _whatsapp_instance
    if _whatsapp_instance is None:
        if settings.WHATSAPP_ADAPTER.lower() == "cloud_api":
            _whatsapp_instance = CloudAPIWhatsAppAdapter()
        else:
            _whatsapp_instance = MockWhatsAppAdapter()
    return _whatsapp_instance

