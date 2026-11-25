import os
import re
import pytest

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

BASE_URL = "http://localhost:8000"


def test_no_sms_text_anywhere():
    """Verify zero SMS text across static frontend files."""
    static_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app", "static")
    for fname in os.listdir(static_dir):
        if fname.endswith((".html", ".js", ".css")):
            fpath = os.path.join(static_dir, fname)
            with open(fpath, "r", encoding="utf-8") as f:
                content = f.read()
                assert "SMS blasts" not in content, f"Found 'SMS blasts' in {fname}"
                assert " SMS " not in content, f"Found ' SMS ' in {fname}"
                assert "& SMS" not in content, f"Found '& SMS' in {fname}"


def test_playwright_acceptance():
    if not sync_playwright:
        pytest.skip("Playwright python package not installed in this environment")
    """
    Playwright end-to-end tests:
    - owner has no Add Staff button
    - org admin adds staff only to own company (company field locked)
    - sidebar shows the right items for each role
    - owner POST /api/v1/users returns 403 for supervisor and agent
    - campaigns cannot be enabled without voice or whatsapp
    - sidebar mobile collapsible
    """
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path="/home/mobapps/.cache/ms-playwright/chromium-1091/chrome-linux/chrome",
            headless=True,
            args=["--no-sandbox", "--disable-setuid-sandbox"]
        )
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()

        # 1. Login as Platform Owner
        page.goto(f"{BASE_URL}/platform/login")
        page.fill("#emailInput", "owner@callcentre.platform")
        page.fill("#passwordInput", "OwnerPass123!")
        page.click('button[type="submit"]')

        page.wait_for_url("**/platform-owner*")
        page.wait_for_selector("#platform-sidebar")
        page.wait_for_selector("#platform-topbar")

        # Verify Minimal Top Bar
        topbar_user = page.text_content(".topbar-user-pill")
        topbar_role = page.text_content(".topbar-role-badge")
        assert "Platform Owner" in topbar_user or "owner@callcentre.platform" in topbar_user
        assert "Platform Owner" in topbar_role

        # Verify Sidebar items for Platform Owner
        sidebar_items = page.locator("#platform-sidebar-nav .sidebar-nav-item").all_text_contents()
        sidebar_text = " ".join(sidebar_items)
        assert "Dashboard" in sidebar_text
        assert "Organisations" in sidebar_text
        assert "All Staff" in sidebar_text

        # Verify Owner has no Add Staff button in All Staff tab
        page.click('a[href="/platform-owner#staff"]')
        page.wait_for_timeout(500)
        add_staff_btn = page.query_selector('#tab-staff button:has-text("Add Staff")')
        assert add_staff_btn is None, "Owner must NOT have an 'Add Staff Member' button on the All Staff tab"

        # Verify API: Owner POST /api/v1/users returns 403 for supervisor and agent
        owner_token = page.evaluate("() => sessionStorage.getItem('access_token')")
        orgs_res = page.request.get(f"{BASE_URL}/api/v1/admin/organisations", headers={"Authorization": f"Bearer {owner_token}"})
        assert orgs_res.status == 200
        orgs = orgs_res.json()
        assert len(orgs) > 0
        test_org_id = orgs[0]["id"]

        # Owner creating agent -> 403
        agent_res = page.request.post(
            f"{BASE_URL}/api/v1/users/",
            headers={"Authorization": f"Bearer {owner_token}", "Content-Type": "application/json"},
            data={"full_name": "Test Agent", "email": "pw_test_agent@example.com", "role": "agent", "password": "Password123!", "organisation_id": test_org_id}
        )
        assert agent_res.status == 403, f"Expected 403 when owner creates agent, got {agent_res.status}"

        # Owner creating supervisor -> 403
        sup_res = page.request.post(
            f"{BASE_URL}/api/v1/users/",
            headers={"Authorization": f"Bearer {owner_token}", "Content-Type": "application/json"},
            data={"full_name": "Test Sup", "email": "pw_test_sup@example.com", "role": "supervisor", "password": "Password123!", "organisation_id": test_org_id}
        )
        assert sup_res.status == 403, f"Expected 403 when owner creates supervisor, got {sup_res.status}"

        # Campaigns dependency check: cannot enable campaigns without voice or whatsapp
        invalid_limits = page.request.post(
            f"{BASE_URL}/api/v1/admin/organisations/{test_org_id}/limits",
            headers={"Authorization": f"Bearer {owner_token}", "Content-Type": "application/json"},
            data={"enabled_channels": ["campaigns"]}
        )
        assert invalid_limits.status == 422

        # 2. Login as Org Admin (Priya @ Sunrise Clinic) via company login url
        page.goto(f"{BASE_URL}/c/sunrise-clinic/login")
        page.fill("#emailInput", "priya@sunriseclinic.com")
        page.fill("#passwordInput", "DemoPass123!")
        page.click('button[type="submit"]')

        page.wait_for_url("**/reports*")
        page.wait_for_selector("#platform-sidebar")
        page.wait_for_selector("#platform-topbar")

        # Topbar for Org Admin
        admin_org = page.text_content(".topbar-org-pill")
        assert "Sunrise Clinic" in admin_org

        # Sidebar shows right items for role and enabled services
        admin_sidebar = page.locator("#platform-sidebar-nav .sidebar-nav-item").all_text_contents()
        admin_sidebar_text = " ".join(admin_sidebar)
        assert "Reports" in admin_sidebar_text
        assert "Team & Staff" in admin_sidebar_text
        # Sunrise Clinic does not have chat or whatsapp enabled, so Chat & WhatsApp must not appear
        assert "Chat & WhatsApp" not in admin_sidebar_text

        # Org admin adds staff only to own company
        page.click('button:has-text("+ Add Staff Member")')
        page.wait_for_selector("#add-staff-modal", state="visible")

        # Company field locked/readonly
        company_val = page.input_value("#new-staff-company")
        assert company_val == "Sunrise Clinic"
        assert page.get_attribute("#new-staff-company", "readonly") is not None

        # Add staff member successfully
        new_email = f"staff_{os.getpid()}@sunriseclinic.com"
        page.fill("#new-staff-name", "Sunrise Assistant")
        page.fill("#new-staff-email", new_email)
        page.fill("#new-staff-pass", "StrongPass123!")
        page.click('#add-staff-modal button[type="submit"]')
        page.wait_for_selector("#add-staff-modal", state="hidden")

        # 3. Mobile responsiveness check
        page.set_viewport_size({"width": 375, "height": 667})
        page.wait_for_timeout(300)
        assert page.is_visible("#sidebar-toggle-btn")

        browser.close()


if __name__ == "__main__":
    test_no_sms_text_anywhere()
    print("✓ test_no_sms_text_anywhere passed!")
    test_playwright_acceptance()
    print("✓ test_playwright_acceptance passed!")
