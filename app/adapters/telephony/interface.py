from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from pydantic import BaseModel


class TelephonyCallState(BaseModel):
    call_sid: str
    from_number: str
    to_number: str
    status: str
    outcome: Optional[str] = None
    duration_seconds: int = 0
    is_recording: bool = True
    recording_url: Optional[str] = None
    transferred_to: Optional[str] = None


class TelephonyAdapter(ABC):
    @abstractmethod
    def initiate_call(self, from_number: str, to_number: str) -> TelephonyCallState:
        """Place an outbound call or simulate incoming call session."""
        pass

    @abstractmethod
    def transfer_call(self, call_sid: str, target_extension: str) -> bool:
        """Warm-transfer an active call to an agent softphone, department queue, or SIP endpoint."""
        pass

    @abstractmethod
    def hangup_call(self, call_sid: str, outcome: Optional[str] = None) -> bool:
        """Terminate the call session and finalize recording placeholder."""
        pass

    @abstractmethod
    def get_recording_placeholder(self, call_sid: str) -> str:
        """Return the recording URL / placeholder for audit and compliance playback."""
        pass

    @abstractmethod
    def get_call_state(self, call_sid: str) -> Optional[TelephonyCallState]:
        """Fetch current live telephony call state."""
        pass
