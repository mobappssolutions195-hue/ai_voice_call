import re
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.models.call import CallSession, CallStatus, CallOutcome
from app.models.ticket import Ticket, TicketPriority, TicketStatus
from app.adapters.factory import get_telephony_adapter
from app.adapters.telephony.mock import MockTelephonyAdapter
from app.core.database import SessionLocal


def test_telephony_adapter_interface():
    """Verify TelephonyAdapter contract and mock implementation."""
    adapter = get_telephony_adapter()
    assert isinstance(adapter, MockTelephonyAdapter)

    # 1. Initiate Call
    state = adapter.initiate_call("+15551234567", "+18005550199")
    assert state.call_sid.startswith("CA_")
    assert state.status == "in_progress"
    assert "storage.callcentre.demo" in (state.recording_url or "")

    # 2. Transfer Call
    transferred = adapter.transfer_call(state.call_sid, "fraud_queue")
    assert transferred is True
    assert adapter.get_call_state(state.call_sid).status == "transferred"
    assert adapter.get_call_state(state.call_sid).transferred_to == "fraud_queue"

    # 3. Hangup Call
    hungup = adapter.hangup_call(state.call_sid, outcome="ai_resolved")
    assert hungup is True
    assert adapter.get_call_state(state.call_sid).status == "completed"
    assert adapter.get_call_state(state.call_sid).outcome == "ai_resolved"


def test_voice_call_lifecycle_and_outcome(client: TestClient, token_agent_a: str, token_admin_a: str):
    """
    Test inbound call start, normal conversation turn, billable duration, and resolution outcome.
    """
    # 0. Publish approved business hours documentation in Knowledge Base
    client.post(
        "/api/v1/kb/documents",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "title": "Bank Branch Business Hours",
            "source_type": "policy",
            "category": "General",
            "content": "Meridian Trust Bank branches are open Monday through Friday from 9:00 AM to 5:00 PM.",
            "status": "published"
        }
    )

    # 1. Start Call
    start_res = client.post(
        "/api/v1/voice/call/start",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={
            "caller_number": "+15553334444",
            "customer_name": "Eleanor Vance"
        }
    )
    assert start_res.status_code == 201
    call = start_res.json()
    call_id = call["id"]
    assert call["status"] == "in_progress"
    assert call["caller_number"] == "+15553334444"
    assert call["customer_name"] == "Eleanor Vance"
    assert "storage.callcentre.demo/recordings" in call["recording_url"]

    # 2. Normal Speech Turn (Hours inquiry)
    turn_res = client.post(
        f"/api/v1/voice/call/{call_id}/turn",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"user_speech_transcript": "What are your business hours?"}
    )
    assert turn_res.status_code == 200
    turn_data = turn_res.json()
    assert turn_data["is_escalated"] is False
    assert len(turn_data["ai_speech_text"]) > 10
    assert turn_data["outcome"] == "ai_resolved"

    # 3. End Call
    end_res = client.post(
        f"/api/v1/voice/call/{call_id}/end",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"reason": "caller_hangup"}
    )
    assert end_res.status_code == 200
    end_data = end_res.json()
    assert end_data["status"] == "completed"
    assert end_data["outcome"] == "ai_resolved"
    assert end_data["duration_seconds"] >= 5


def test_silence_and_unclear_speech_reprompts(client: TestClient, token_agent_a: str):
    """
    Test polite reprompts for silence and inaudible/unclear speech:
    - Silence does not fail or escalate prematurely; AI prompts caller politely.
    - Unclear speech politely asks caller to repeat.
    """
    # Start call
    start_res = client.post(
        "/api/v1/voice/call/start",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"caller_number": "+15552229988", "customer_name": "Quiet Caller"}
    )
    assert start_res.status_code == 201
    call_id = start_res.json()["id"]

    # 1. Send Silence Turn
    silence_res = client.post(
        f"/api/v1/voice/call/{call_id}/turn",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"is_silence": True, "user_speech_transcript": ""}
    )
    assert silence_res.status_code == 200
    silence_data = silence_res.json()
    assert silence_data["reprompt_type"] == "silence"
    assert silence_data["is_escalated"] is False
    assert "didn't hear anything" in silence_data["ai_speech_text"]

    # 2. Send Inaudible / Unclear Turn
    unclear_res = client.post(
        f"/api/v1/voice/call/{call_id}/turn",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"is_unclear": True, "user_speech_transcript": "[UNCLEAR]"}
    )
    assert unclear_res.status_code == 200
    unclear_data = unclear_res.json()
    assert unclear_data["reprompt_type"] == "unclear"
    assert unclear_data["is_escalated"] is False
    assert "didn't quite catch that" in unclear_data["ai_speech_text"]


def test_escalation_department_queue_and_agent_acceptance(
    client: TestClient,
    token_agent_a: str,
    token_admin_a: str
):
    """
    Test Escalation Flow:
    1. AI escalates complaint / low confidence inquiry.
    2. Call is placed in department queue with ticket reference.
    3. Agent Dashboard queue endpoint reveals call with caller details & AI summary.
    4. Agent accepts call from queue -> status transitions, ticket is reassigned.
    """
    # 1. Start Call
    start_res = client.post(
        "/api/v1/voice/call/start",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={
            "caller_number": "+15558889911",
            "customer_name": "Marcus Aurelius"
        }
    )
    assert start_res.status_code == 201
    call_id = start_res.json()["id"]

    # 2. Trigger Escalation Turn (Complaint regarding overdraft fee)
    turn_res = client.post(
        f"/api/v1/voice/call/{call_id}/turn",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"user_speech_transcript": "I want to file a formal complaint about an unexpected overdraft penalty."}
    )
    assert turn_res.status_code == 200
    turn_data = turn_res.json()
    assert turn_data["is_escalated"] is True
    assert turn_data["is_queued"] is True
    assert turn_data["outcome"] == "transferred"
    assert turn_data["created_ticket_number"] is not None
    ticket_ref = turn_data["created_ticket_number"]
    assert "BNK-" in ticket_ref

    # 3. Agent Dashboard: Query live department queue
    queue_res = client.get(
        "/api/v1/voice/queue",
        headers={"Authorization": f"Bearer {token_agent_a}"}
    )
    assert queue_res.status_code == 200
    queue_items = queue_res.json()
    assert len(queue_items) >= 1

    queued_call = next((item for item in queue_items if item["call_id"] == call_id), None)
    assert queued_call is not None
    assert queued_call["customer_name"] == "Marcus Aurelius"
    assert queued_call["caller_number"] == "+15558889911"
    assert queued_call["ticket_reference"] == ticket_ref
    assert "overdraft" in queued_call["ai_conversation_summary"].lower()

    # 4. Agent Accepts Call from Queue
    accept_res = client.post(
        f"/api/v1/voice/queue/{call_id}/accept",
        headers={"Authorization": f"Bearer {token_agent_a}"}
    )
    assert accept_res.status_code == 200
    accepted_call = accept_res.json()
    assert accepted_call["status"] == "in_progress"
    assert accepted_call["is_queued"] is False
    assert accepted_call["transferred_to_agent_id"] is not None

    # Verify queue is now updated
    queue_res_after = client.get(
        "/api/v1/voice/queue",
        headers={"Authorization": f"Bearer {token_agent_a}"}
    )
    assert not any(item["call_id"] == call_id for item in queue_res_after.json())


def test_escalation_when_no_agent_available_creates_follow_up_ticket(
    client: TestClient,
    token_agent_a: str
):
    """
    Test Escalation with No Agent Available:
    - When no agent is available to pick up (simulate_no_agent=True),
      the call is completed as voicemail outcome and an urgent follow-up callback ticket is created.
    """
    start_res = client.post(
        "/api/v1/voice/call/start",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={
            "caller_number": "+15554443322",
            "customer_name": "Clara Oswald"
        }
    )
    assert start_res.status_code == 201
    call_id = start_res.json()["id"]

    # Customer demands live agent, but no agents are available
    turn_res = client.post(
        f"/api/v1/voice/call/{call_id}/turn",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={
            "user_speech_transcript": "I need to speak to an agent right now about my account dispute.",
            "simulate_no_agent": True
        }
    )
    assert turn_res.status_code == 200
    turn_data = turn_res.json()
    assert turn_data["is_escalated"] is True
    assert turn_data["follow_up_ticket_created"] is True
    assert turn_data["outcome"] == "voicemail"
    assert turn_data["is_queued"] is False
    assert "urgent callback" in turn_data["ai_speech_text"].lower()

    # Verify the associated ticket in DB is marked Urgent with follow-up note
    ticket_num = turn_data["created_ticket_number"]
    assert ticket_num is not None

    ticket_res = client.get(
        f"/api/v1/tickets/?query={ticket_num}",
        headers={"Authorization": f"Bearer {token_agent_a}"}
    )
    assert ticket_res.status_code == 200
    tickets = ticket_res.json()
    assert len(tickets) >= 1
    t = tickets[0]
    assert t["priority"] == "Urgent"
    assert "Follow-up Required" in t["subject"]


def test_browser_simulated_call_page_accessible(client: TestClient):
    """Verify that the browser-based Simulated Call page is accessible via FastAPI."""
    res1 = client.get("/demo/call")
    assert res1.status_code == 200
    assert "Enterprise Voice Call Simulator" in res1.text
    assert "Customer Voice Softphone" in res1.text
    assert "Agent & Supervisor Live Queue" in res1.text

    res2 = client.get("/simulated-call")
    assert res2.status_code == 200
    assert "SpeechRecognition" in res2.text
