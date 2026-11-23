import io
from fastapi.testclient import TestClient
import pypdf


def create_sample_pdf(text: str) -> bytes:
    """Helper to generate an in-memory test PDF."""
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    # Add text annotation / content stream
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_document_upload_txt_and_workflow(client: TestClient, token_admin_a: str):
    """
    Test 1: Document Upload (TXT) and Draft -> Reviewed -> Published Workflow.
    - Draft documents MUST NOT be searchable.
    - Only Published documents are chunked and searchable in vector store.
    """
    txt_content = b"All mortgage applications require proof of income, W-2 forms, and 2 months of bank statements."
    
    # 1. Upload TXT document
    upload_res = client.post(
        "/api/v1/kb/documents/upload",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        files={"file": ("mortgage_guideline.txt", txt_content, "text/plain")},
        data={"category": "Mortgages & Lending"}
    )
    assert upload_res.status_code == 201
    doc = upload_res.json()
    doc_id = doc["id"]
    assert doc["status"] == "draft"
    assert doc["is_published"] is False
    assert doc["version"] == 1

    # 2. Search while in DRAFT -> MUST NOT return any matches
    search_draft = client.post(
        "/api/v1/kb/search",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={"query": "mortgage proof of income W-2", "top_k": 3}
    )
    assert search_draft.status_code == 200
    assert len(search_draft.json()["matches"]) == 0

    # 3. Transition to REVIEWED
    review_res = client.post(
        f"/api/v1/kb/documents/{doc_id}/workflow",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={"status": "reviewed", "change_summary": "Passed initial legal compliance check."}
    )
    assert review_res.status_code == 200
    assert review_res.json()["status"] == "reviewed"
    assert review_res.json()["is_published"] is False

    # 4. Transition to PUBLISHED
    publish_res = client.post(
        f"/api/v1/kb/documents/{doc_id}/workflow",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={"status": "published", "change_summary": "Approved by VP of Lending."}
    )
    assert publish_res.status_code == 200
    assert publish_res.json()["status"] == "published"
    assert publish_res.json()["is_published"] is True
    assert publish_res.json()["version"] == 3

    # 5. Search while PUBLISHED -> MUST return top-k matches with high similarity
    search_pub = client.post(
        "/api/v1/kb/search",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={"query": "mortgage proof of income W-2", "top_k": 3}
    )
    assert search_pub.status_code == 200
    matches = search_pub.json()["matches"]
    assert len(matches) > 0
    assert matches[0]["similarity_score"] >= 0.75
    assert "W-2 forms" in matches[0]["content"]


def test_document_version_history(client: TestClient, token_admin_a: str):
    """
    Test 2: Version History and Snapshot Tracking.
    Verifies that every update or workflow change creates a new version record.
    """
    # 1. Create document
    create_res = client.post(
        "/api/v1/kb/documents",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "title": "Savings Account Minimum Balance Policy",
            "content": "Minimum balance is $500 to avoid maintenance fee.",
            "status": "draft"
        }
    )
    assert create_res.status_code == 201
    doc_id = create_res.json()["id"]

    # 2. Update content -> Version 2
    update_res = client.patch(
        f"/api/v1/kb/documents/{doc_id}",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "content": "Minimum balance is updated to $300 to avoid maintenance fee.",
            "change_summary": "Reduced fee threshold for retail accounts."
        }
    )
    assert update_res.status_code == 200
    assert update_res.json()["version"] == 2

    # 3. Fetch version history
    versions_res = client.get(
        f"/api/v1/kb/documents/{doc_id}/versions",
        headers={"Authorization": f"Bearer {token_admin_a}"}
    )
    assert versions_res.status_code == 200
    versions = versions_res.json()
    assert len(versions) == 2
    assert versions[0]["version_number"] == 1
    assert "$500" in versions[0]["content"]
    assert versions[1]["version_number"] == 2
    assert "$300" in versions[1]["content"]


def test_faq_workflow_and_vector_embedding(client: TestClient, token_admin_a: str):
    """
    Test 3: Q&A entry creation and publishing.
    """
    # 1. Create draft FAQ
    faq_res = client.post(
        "/api/v1/kb/faqs",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "question": "What is the daily ATM withdrawal limit?",
            "answer": "Standard debit cards have a daily ATM cash withdrawal limit of $1,000.",
            "category": "Cards & Security",
            "status": "draft"
        }
    )
    assert faq_res.status_code == 201
    faq_id = faq_res.json()["id"]
    assert faq_res.json()["is_published"] is False

    # 2. Publish FAQ
    pub_res = client.post(
        f"/api/v1/kb/faqs/{faq_id}/workflow",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={"status": "published"}
    )
    assert pub_res.status_code == 200
    assert pub_res.json()["is_published"] is True

    # 3. Search for ATM limit
    search_res = client.post(
        "/api/v1/kb/search",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={"query": "ATM cash withdrawal limit", "top_k": 3}
    )
    assert search_res.status_code == 200
    matches = search_res.json()["matches"]
    assert len(matches) > 0
    assert "1,000" in matches[0]["content"]


def test_retrieval_service_cross_tenant_isolation(client: TestClient, token_admin_a: str, token_admin_b: str):
    """
    Test 4: Cross-Tenant Isolation in Vector Retrieval.
    Org A (Bank) published chunks must NEVER be retrieved by Org B (Clinic).
    """
    # Ensure Org A has a published document about wire transfers
    client.post(
        "/api/v1/kb/documents",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "title": "Wire Transfer Cutoff Schedule",
            "content": "Wire transfers submitted before 4:00 PM EST are processed on the same business day.",
            "status": "published"
        }
    )

    # Org A searches for bank topic -> gets results
    res_a = client.post(
        "/api/v1/kb/search",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={"query": "wire transfer cutoff time 4:00 PM", "top_k": 3}
    )
    assert res_a.status_code == 200
    assert len(res_a.json()["matches"]) > 0

    # Org B searches for bank topic -> MUST return 0 matches
    res_b = client.post(
        "/api/v1/kb/search",
        headers={"Authorization": f"Bearer {token_admin_b}"},
        json={"query": "wire transfer cutoff time 4:00 PM", "top_k": 3}
    )
    assert res_b.status_code == 200
    assert len(res_b.json()["matches"]) == 0


def test_unanswered_question_logging(client: TestClient, token_admin_a: str):
    """
    Test 5: Unanswered Questions Logging.
    Queries with no reliable match automatically log to unanswered_questions table.
    """
    # Ask an unanswerable question
    client.post(
        "/api/v1/kb/search",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={"query": "What is the flight schedule for spaceship to Pluto?", "top_k": 3}
    )

    # Check unanswered questions list
    unanswered_res = client.get(
        "/api/v1/kb/unanswered",
        headers={"Authorization": f"Bearer {token_admin_a}"}
    )
    assert unanswered_res.status_code == 200
    items = unanswered_res.json()
    questions = [i["question"] for i in items]
    assert any("Pluto" in q for q in questions)
