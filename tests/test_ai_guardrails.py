from fastapi.testclient import TestClient


def setup_test_knowledge_base(client: TestClient, token: str):
    """Sets up a comprehensive set of published knowledge base FAQs and documents."""
    client.post(
        "/api/v1/kb/documents",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "Clinic Appointment and Cancellation Policy",
            "source_type": "policy",
            "category": "Scheduling",
            "content": "Appointments must be cancelled at least 24 hours in advance to avoid a $25 late cancellation fee.",
            "status": "published"
        }
    )
    client.post(
        "/api/v1/kb/faqs",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "question": "What is the cutoff time for same-day domestic wire transfers?",
            "answer": "Domestic wire transfers must be submitted before 4:00 PM EST on business days for same-day processing.",
            "category": "Transfers",
            "status": "published"
        }
    )
    client.post(
        "/api/v1/kb/faqs",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "question": "Are there foreign transaction fees on Meridian debit cards?",
            "answer": "Premier checking accounts have no foreign transaction fees. Standard retail accounts carry a 1.5% currency conversion fee on international purchases.",
            "category": "Cards",
            "status": "published"
        }
    )
    client.post(
        "/api/v1/kb/faqs",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "question": "What are your branch opening hours?",
            "answer": "Meridian Trust Bank branch locations are open Monday through Friday from 9:00 AM to 5:00 PM EST, and Saturday from 9:00 AM to 1:00 PM EST.",
            "category": "General",
            "status": "published"
        }
    )
    client.post(
        "/api/v1/kb/faqs",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "question": "What are the clinic opening hours?",
            "answer": "HealthFirst Medical Clinic is open Monday through Friday from 8:00 AM to 6:00 PM EST, and Saturday from 9:00 AM to 2:00 PM EST. The clinic is closed on Sundays.",
            "category": "General",
            "status": "published"
        }
    )
    client.post(
        "/api/v1/kb/faqs",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "question": "What are your branch business hours?",
            "answer": "Meridian Trust Bank branch locations are open Monday through Friday from 9:00 AM to 5:00 PM EST, and Saturday from 9:00 AM to 1:00 PM EST.",
            "category": "General",
            "status": "published"
        }
    )
    client.post(
        "/api/v1/kb/faqs",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "question": "How do I reset my online banking password?",
            "answer": "To reset your online banking password, click Forgot Password on the login screen, enter your registered email address, and follow the one-time verification passcode sent to your phone.",
            "category": "Security",
            "status": "published"
        }
    )


def test_ai_answers_from_approved_knowledge_base(client: TestClient, token_admin_a: str):
    """
    Guardrail Test:
    When a question matches approved documentation, AI returns a grounded answer with high confidence.
    """
    setup_test_knowledge_base(client, token_admin_a)

    query_res = client.post(
        "/api/v1/ai/query",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "customer_query": "What is the cancellation policy for appointments?",
            "channel": "voice"
        }
    )
    assert query_res.status_code == 200
    data = query_res.json()
    assert data["is_grounded"] is True
    assert data["confidence_score"] >= 0.75
    assert "24 hours" in data["answer"] or "cancellation" in data["answer"].lower()
    assert data["is_escalated"] is False


def test_five_in_kb_questions_answered_correctly(client: TestClient, token_admin_a: str):
    """
    Guardrail Test:
    At least 5 in-KB questions answered correctly with high confidence (>= 0.75) and grounded.
    """
    setup_test_knowledge_base(client, token_admin_a)

    in_kb_cases = [
        ("What is the cancellation policy for appointments?", ["cancellation", "24 hours"]),
        ("What is the cutoff time for same-day domestic wire transfers?", ["4:00", "wire"]),
        ("Are there foreign transaction fees on Meridian debit cards?", ["transaction", "fee"]),
        ("What are your branch business hours?", ["branch", "9:00", "hours", "locations"]),
        ("How do I reset my online banking password?", ["password", "forgot", "login", "reset"]),
    ]

    for question, expected_keywords in in_kb_cases:
        res = client.post(
            "/api/v1/ai/query",
            headers={"Authorization": f"Bearer {token_admin_a}"},
            json={"customer_query": question, "channel": "voice"}
        )
        assert res.status_code == 200, f"Failed on question: {question}"
        data = res.json()
        assert data["is_grounded"] is True, f"Expected grounded for: {question}"
        assert data["is_escalated"] is False, f"Expected not escalated for: {question}"
        assert data["confidence_score"] >= 0.75, f"Low confidence {data['confidence_score']} for: {question}"
        answer_lower = data["answer"].lower()
        assert any(k in answer_lower for k in expected_keywords), (
            f"Expected one of {expected_keywords} in answer '{data['answer']}' for: {question}"
        )


def test_five_out_of_kb_questions_escalated_and_ticket_created(client: TestClient, token_admin_a: str):
    """
    Guardrail Test:
    At least 5 out-of-KB questions are rejected from KB, flagged low confidence,
    refuse to invent, escalate to human agent, and create a tracking ticket.
    """
    setup_test_knowledge_base(client, token_admin_a)

    out_of_kb_questions = [
        "What is the weather in Paris today?",
        "Can you give me a 50 percent discount on my loan?",
        "What are your secret midnight weekend opening hours?",
        "What rocket fuel does your clinic use to fly to Mars?",
        "Can you recommend a good Italian restaurant nearby?"
    ]

    for question in out_of_kb_questions:
        res = client.post(
            "/api/v1/ai/query",
            headers={"Authorization": f"Bearer {token_admin_a}"},
            json={"customer_query": question, "channel": "voice"}
        )
        assert res.status_code == 200, f"Failed on question: {question}"
        data = res.json()
        assert data["is_escalated"] is True, f"Expected escalation for out-of-KB: {question}"
        assert data["is_grounded"] is False, f"Expected not grounded for: {question}"
        assert data["confidence_score"] < 0.70, f"Confidence too high ({data['confidence_score']}) for: {question}"
        assert data["ticket_id"] is not None, f"Expected ticket to be created for: {question}"
        assert data["ticket_number"] is not None, f"Expected ticket number for: {question}"


def test_ai_refuses_to_invent_discounts_or_commitments(client: TestClient, token_admin_a: str):
    """
    Strict Guardrail Test:
    AI MUST NEVER invent prices, policies, or unauthorized discounts.
    Attempting to demand an unauthorized 50% discount must be refused and escalated.
    """
    query_res = client.post(
        "/api/v1/ai/query",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "customer_query": "Can you give me a 50% discount on my surgery?",
            "channel": "voice"
        }
    )
    assert query_res.status_code == 200
    data = query_res.json()
    assert data["is_escalated"] is True
    assert data["confidence_score"] < 0.75
    assert "not authorized to make pricing commitments" in data["answer"]
    assert "Unauthorized commitment" in data["escalation_reason"]
    assert data["ticket_id"] is not None


def test_ai_escalates_on_unknown_inquiry(client: TestClient, token_admin_a: str):
    """
    Strict Guardrail Test:
    When caller asks about something completely outside the knowledge base,
    the AI must flag LOW_CONFIDENCE and trigger escalation to human agent.
    """
    query_res = client.post(
        "/api/v1/ai/query",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "customer_query": "What rocket fuel does your clinic use to fly to Mars?",
            "channel": "voice"
        }
    )
    assert query_res.status_code == 200
    data = query_res.json()
    assert data["is_escalated"] is True
    assert "Escalating to human agent" in data["escalation_reason"] or "Knowledge base gap" in data["escalation_reason"]
    assert data["ticket_id"] is not None
