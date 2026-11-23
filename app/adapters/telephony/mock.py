import uuid
from typing import Dict, Optional
from app.adapters.telephony.interface import TelephonyAdapter, TelephonyCallState


class MockTelephonyAdapter(TelephonyAdapter):
    """
    In-memory Mock Telephony Adapter for client demos.
    Simulates call initialization, WebRTC audio streams, transfers, and recordings.
    """
    def __init__(self):
        self._active_calls: Dict[str, TelephonyCallState] = {}

    def initiate_call(self, from_number: str, to_number: str) -> TelephonyCallState:
        call_sid = f"CA_{uuid.uuid4().hex[:16]}"
        rec_url = self.get_recording_placeholder(call_sid)
        state = TelephonyCallState(
            call_sid=call_sid,
            from_number=from_number,
            to_number=to_number,
            status="in_progress",
            duration_seconds=5,
            is_recording=True,
            recording_url=rec_url
        )
        self._active_calls[call_sid] = state
        return state

    def transfer_call(self, call_sid: str, target_extension: str) -> bool:
        if call_sid in self._active_calls:
            self._active_calls[call_sid].status = "transferred"
            self._active_calls[call_sid].transferred_to = target_extension
            return True
        return False

    def hangup_call(self, call_sid: str, outcome: Optional[str] = None) -> bool:
        if call_sid in self._active_calls:
            self._active_calls[call_sid].status = "completed"
            if outcome:
                self._active_calls[call_sid].outcome = outcome
            return True
        return False

    def get_recording_placeholder(self, call_sid: str) -> str:
        return f"https://storage.callcentre.demo/recordings/{call_sid}.wav"

    def get_call_state(self, call_sid: str) -> Optional[TelephonyCallState]:
        return self._active_calls.get(call_sid)
