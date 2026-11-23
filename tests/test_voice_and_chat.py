from fastapi.testclient import TestClient


def test_voice_simulation_and_barge_in(client: TestClient, token_agent_a: str):
    """
    Voice Simulation Test:
    Simulates inbound telephone call, conversational speech turn, barge-in interruption, and hangup.
    """
    # 1. Start Call
    start_res = client.post(
        "/api/v1/voice/call/start",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={
            "caller_number": "+15551112233",
            "customer_name": "Test Caller"
        }
    )
    assert start_res.status_code == 201
    call = start_res.json()
    call_id = call["id"]
    assert "CA_" in call["call_sid"]
    assert call["status"] == "in_progress"

    # 2. Conversational Turn
    turn_res = client.post(
        f"/api/v1/voice/call/{call_id}/turn",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"user_speech_transcript": "Can I cancel my appointment on Saturday?"}
    )
    assert turn_res.status_code == 200
    turn_data = turn_res.json()
    assert turn_data["latency_ms"] < 2500  # Within target latency
    assert len(turn_data["ai_speech_text"]) > 10

    # 3. Barge-in Interruption
    barge_res = client.post(
        f"/api/v1/voice/call/{call_id}/barge-in",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"user_speech_interruption": "Wait, I actually want to speak to a real person!"}
    )
    assert barge_res.status_code == 200
    barge_data = barge_res.json()
    assert barge_data["is_interrupted"] is True
    assert barge_data["is_escalated"] is True

    # 4. End Call
    end_res = client.post(
        f"/api/v1/voice/call/{call_id}/end",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"reason": "caller_hangup"}
    )
    assert end_res.status_code == 200
    assert end_res.json()["status"] == "completed"


def test_webchat_session_and_messages(client: TestClient, token_agent_a: str):
    """
    Webchat Test:
    Starts customer chat session, sends customer inquiry, verifies AI answers from knowledge base.
    """
    # 1. Start Chat
    session_res = client.post(
        "/api/v1/chat/sessions",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"customer_name": "Web Visitor", "channel": "web"}
    )
    assert session_res.status_code == 201
    session_id = session_res.json()["id"]

    # 2. Send Message
    msg_res = client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"content": "What are your business hours?"}
    )
    assert msg_res.status_code == 200
    assert msg_res.json()["sender"] == "ai"
    assert len(msg_res.json()["content"]) > 10

