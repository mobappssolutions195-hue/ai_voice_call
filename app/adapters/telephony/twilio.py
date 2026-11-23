from typing import Optional
from app.adapters.telephony.interface import TelephonyAdapter, TelephonyCallState
from app.adapters.telephony.mock import MockTelephonyAdapter


class TwilioTelephonyAdapter(TelephonyAdapter):
    """Production Twilio / SIP Trunk connector stub (configured via TWILIO_ACCOUNT_SID)."""
    def __init__(self, account_sid: str = "", auth_token: str = ""):
        self.account_sid = account_sid
        self.auth_token = auth_token
        self._mock = MockTelephonyAdapter()

    def initiate_call(self, from_number: str, to_number: str) -> TelephonyCallState:
        return self._mock.initiate_call(from_number, to_number)

    def transfer_call(self, call_sid: str, target_extension: str) -> bool:
        return self._mock.transfer_call(call_sid, target_extension)

    def hangup_call(self, call_sid: str, outcome: Optional[str] = None) -> bool:
        return self._mock.hangup_call(call_sid, outcome)

    def get_recording_placeholder(self, call_sid: str) -> str:
        return f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid or 'AC_DEMO'}/Recordings/{call_sid}.wav"

    def get_call_state(self, call_sid: str) -> Optional[TelephonyCallState]:
        return self._mock.get_call_state(call_sid)
