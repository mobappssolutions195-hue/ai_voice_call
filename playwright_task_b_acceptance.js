/**
 * Acceptance Test for TASK B:
 * - Onboarding Wizard (4 Steps)
 * - Single-transaction creation + Transactional Rollback test
 * - Company-branded login at /c/<slug>/login
 * - Forced password-change screen on first login
 * - Org Admin Team & Staff management (create agent)
 * - Agent login into /agent-workspace
 */

const { chromium } = require('/home/mobapps/.cache/ms-playwright-go/1.57.0/package');
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');

const SCREENSHOT_DIR = path.join(__dirname, 'demo_recording', 'task_b_screenshots');
if (!fs.existsSync(SCREENSHOT_DIR)) {
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
}

let totalAssertions = 0;
let passedAssertions = 0;

function assert(condition, message) {
  totalAssertions++;
  if (!condition) {
    console.error(`❌ FAILED: ${message}`);
    throw new Error(`Assertion failed: ${message}`);
  }
  passedAssertions++;
  console.log(`✅ [PASS ${passedAssertions}] ${message}`);
}

(async () => {
  // Clean up any test records in DB to guarantee idempotency
  try {
    execSync('docker exec callcentre_postgres psql -U postgres -d callcentre_db -c "DELETE FROM users WHERE email LIKE \'%metro%\'; DELETE FROM organisations WHERE slug LIKE \'%metro%\' OR slug LIKE \'%rollback%\';"', { stdio: 'ignore' });
  } catch (_) {}
  console.log('================================================================');
  console.log('🚀 RUNNING PLAYWRIGHT ACCEPTANCE TEST FOR TASK B: ONBOARDING');
  console.log('================================================================\n');

  const browser = await chromium.launch({
    executablePath: '/home/mobapps/.cache/ms-playwright/chromium-1097/chrome-linux/chrome',
    headless: true,
    args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage']
  });

  const context = await browser.newContext({
    viewport: { width: 1280, height: 800 }
  });
  const page = await context.newPage();

  try {
    // -------------------------------------------------------------
    // TEST 1: Transactional Rollback Test
    // -------------------------------------------------------------
    console.log('\n--- 1. Testing Transactional Rollback on Onboarding Failure ---');
    
    // Obtain owner token
    const loginOwnerRes = await page.request.post('http://localhost:8000/api/v1/auth/login', {
      form: {
        username: 'owner@callcentre.platform',
        password: 'OwnerPass123!',
        portal: 'platform'
      }
    });
    assert(loginOwnerRes.status() === 200, 'Obtained platform owner authorization token');
    const ownerToken = (await loginOwnerRes.json()).access_token;

    // Attempt onboarding with an existing email (causes conflict error in transaction)
    const rollbackRes = await page.request.post('http://localhost:8000/api/v1/organisations/onboard', {
      headers: {
        'Authorization': `Bearer ${ownerToken}`
      },
      data: {
        name: "Rollback Test Agency",
        slug: "rollback-test-agency",
        timezone: "UTC",
        admin_full_name: "Rollback Admin",
        admin_email: "admin@meridianbank.com", // CONFLICT: Already exists!
        admin_password: "RollbackPass123!"
      }
    });

    assert(rollbackRes.status() === 400, `Onboarding failed with HTTP 400 on conflict (status: ${rollbackRes.status()})`);
    
    // Check that neither the organisation nor its login portal were committed
    const brandingRes = await page.request.get('http://localhost:8000/api/v1/public/organisations/rollback-test-agency/branding');
    assert(brandingRes.status() === 404, 'Public branding returns 404 (no partial organisation committed)');

    const portalRes = await page.request.get('http://localhost:8000/c/rollback-test-agency/login');
    assert(portalRes.status() === 404, 'Dedicated company login portal returns 404 (complete rollback confirmed)');

    console.log('📸 Capturing 01_rollback_verified...');
    await page.goto('http://localhost:8000/c/rollback-test-agency/login');
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '01_rollback_verified.png') });

    // -------------------------------------------------------------
    // TEST 2: Platform Owner Logs In & Opens 4-Step Onboarding Wizard
    // -------------------------------------------------------------
    console.log('\n--- 2. Platform Owner Login & Onboarding Wizard ---');
    await page.goto('http://localhost:8000/platform/login', { waitUntil: 'networkidle' });
    await page.fill('#emailInput', 'owner@callcentre.platform');
    await page.fill('#passwordInput', 'OwnerPass123!');
    await page.click('#submitBtn');

    await page.waitForURL('**/platform-owner', { timeout: 10000 });
    assert(page.url().includes('/platform-owner'), 'Owner successfully logged in to /platform-owner');
    await page.waitForTimeout(1000);
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '02_platform_owner_dashboard.png') });

    // Switch to Organisations tab
    await page.click('span:has-text("Organisations & Quotas")');
    await page.waitForSelector('#tab-organisations.active');

    // Open Onboarding Wizard Modal
    const onboardBtn = await page.$('button:has-text("+ Onboard New Organisation")');
    assert(onboardBtn !== null, 'Found "+ Onboard New Organisation" button on owner dashboard');
    await onboardBtn.click();
    await page.waitForSelector('#new-org-modal', { state: 'visible' });

    // Step 1: Fill Company Details & auto-slug
    await page.fill('#wiz-name', 'Metro Transit');
    await page.waitForTimeout(300);
    const slugVal = await page.inputValue('#wiz-slug');
    assert(slugVal === 'metro-transit', `Auto-suggested slug matches company name: '${slugVal}'`);

    await page.selectOption('#wiz-timezone', 'America/New_York');
    await page.fill('#wiz-languages', 'en, es');
    await page.fill('#wiz-hours-start', '08:00');
    await page.fill('#wiz-hours-end', '20:00');
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '03_wizard_step1_company.png') });

    // Navigate to Step 2
    await page.click('#wiz-btn-next');
    await page.waitForSelector('#wizard-pane-2.active');

    // Step 2: Branding & Voice
    await page.fill('#wiz-logo', 'https://images.unsplash.com/photo-1544620347-c4fd4a3d5957?w=128');
    await page.fill('#wiz-color-hex', '#0284c7');
    await page.fill('#wiz-greeting', 'Thank you for contacting Metro Transit customer assistance.');
    await page.selectOption('#wiz-voice', 'aura-asteria-en');
    await page.fill('#wiz-phones', '+18005550999');
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '04_wizard_step2_branding.png') });

    // Navigate to Step 3
    await page.click('#wiz-btn-next');
    await page.waitForSelector('#wizard-pane-3.active');

    // Step 3: Quotas & Limits
    await page.fill('#wiz-calls', '25');
    await page.fill('#wiz-quota', '8000');
    await page.fill('#wiz-messaging', '1500');
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '05_wizard_step3_limits.png') });

    // Navigate to Step 4
    await page.click('#wiz-btn-next');
    await page.waitForSelector('#wizard-pane-4.active');

    // Step 4: First Company Admin
    await page.fill('#wiz-admin-name', 'Metro Transit Admin');
    await page.fill('#wiz-admin-email', 'admin@metrotransit.com');
    await page.fill('#wiz-admin-password', 'TempMetroPass123!');
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '06_wizard_step4_admin.png') });

    // Submit Onboarding
    console.log('Submitting Onboarding Wizard...');
    await page.click('#wiz-btn-submit');
    await page.waitForSelector('#wizard-pane-success.active', { timeout: 10000 });

    const displayedLoginUrl = await page.inputValue('#wiz-login-url-display');
    assert(displayedLoginUrl.includes('/c/metro-transit/login'), `Success pane shows company login URL: '${displayedLoginUrl}'`);

    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '07_wizard_success_modal.png') });

    // Click Copy Button
    await page.click('#btn-copy-url');
    await page.waitForTimeout(500);

    // -------------------------------------------------------------
    // TEST 3: Open /c/metro-transit/login & Verify Company Branding
    // -------------------------------------------------------------
    console.log('\n--- 3. Opening Dedicated Company Portal: /c/metro-transit/login ---');
    await page.goto('http://localhost:8000/c/metro-transit/login', { waitUntil: 'networkidle' });
    await page.waitForSelector('#authCard', { state: 'visible', timeout: 5000 });

    const companyNameEl = await page.innerText('#brandTitle');
    assert(companyNameEl.includes('Metro Transit'), `Dedicated login portal displays company branding name: '${companyNameEl}'`);
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '08_metro_login_page.png') });

    // -------------------------------------------------------------
    // TEST 4: Log in with Temporary Password -> Forced Password Change Screen
    // -------------------------------------------------------------
    console.log('\n--- 4. Admin First Login with Temporary Password ---');
    await page.fill('#emailInput', 'admin@metrotransit.com');
    await page.fill('#passwordInput', 'TempMetroPass123!');
    await page.click('#submitBtn');

    // Forced password change card must be visible, login card hidden
    await page.waitForSelector('#changePasswordCard', { state: 'visible', timeout: 5000 });
    const isLoginCardHidden = await page.$eval('#authCard', el => window.getComputedStyle(el).display === 'none');
    assert(isLoginCardHidden, 'Standard login form is hidden when must_change_password=True');

    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '09_forced_password_change_card.png') });

    // -------------------------------------------------------------
    // TEST 5: Complete Password Change & Land on Reports Dashboard
    // -------------------------------------------------------------
    console.log('\n--- 5. Completing Forced Password Change ---');
    await page.fill('#cpNewPassword', 'PermanentMetroPass456!');
    await page.fill('#cpConfirmPassword', 'PermanentMetroPass456!');
    await page.click('#cpSubmitBtn');

    await page.waitForURL('**/reports', { timeout: 10000 });
    assert(page.url().includes('/reports'), 'Admin automatically redirected to /reports after updating password');
    await page.waitForTimeout(1500);

    const tenantBadge = await page.innerText('#tenant-badge');
    assert(tenantBadge.toLowerCase().includes('metro transit'), `Reports header displays new tenant badge: '${tenantBadge}'`);
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '10_metro_admin_reports.png') });

    // -------------------------------------------------------------
    // TEST 6: Org Admin Creates Agent in Team & Staff Management
    // -------------------------------------------------------------
    console.log('\n--- 6. Org Admin Creates Agent via Staff Management ---');
    const addStaffBtn = await page.$('button:has-text("+ Add Staff Member")');
    assert(addStaffBtn !== null, 'Found "+ Add Staff Member" button on Reports page');
    await addStaffBtn.click();
    await page.waitForSelector('#add-staff-modal', { state: 'visible' });

    await page.fill('#new-staff-name', 'Metro Frontline Agent');
    await page.fill('#new-staff-email', 'agent.metro@metrotransit.com');
    await page.selectOption('#new-staff-role', 'agent');
    await page.fill('#new-staff-pass', 'AgentPass123!');

    await page.click('#add-staff-modal button[type="submit"]');
    await page.waitForSelector('#add-staff-modal', { state: 'hidden', timeout: 5000 });
    
    // Wait for async loadStaff() to re-render the table with the new agent
    await page.waitForFunction(() => {
      const tbody = document.getElementById('staff-tbody');
      return tbody && tbody.innerText.includes('agent.metro@metrotransit.com');
    }, { timeout: 10000 });

    const staffTableContent = await page.innerText('#staff-tbody');
    assert(staffTableContent.includes('agent.metro@metrotransit.com'), 'Staff table updated with new agent email: agent.metro@metrotransit.com');
    assert(staffTableContent.includes('Metro Frontline Agent'), 'Staff table updated with agent full name');
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '11_staff_agent_created.png') });

    // -------------------------------------------------------------
    // TEST 7: Logout & Log In as the Created Agent
    // -------------------------------------------------------------
    console.log('\n--- 7. Logout & Agent Login into Agent Workspace ---');
    await page.evaluate(() => window.platformLogout());
    await page.waitForURL('**/c/metro-transit/login**', { timeout: 8000 });
    assert(page.url().includes('/c/metro-transit/login'), 'Admin logout correctly returned to company login URL /c/metro-transit/login');

    // Agent Login
    await page.waitForSelector('#authCard', { state: 'visible', timeout: 5000 });
    await page.fill('#emailInput', 'agent.metro@metrotransit.com');
    await page.fill('#passwordInput', 'AgentPass123!');
    await page.click('#submitBtn');

    await page.waitForURL('**/agent-workspace', { timeout: 10000 });
    assert(page.url().includes('/agent-workspace'), 'Agent successfully logged in and redirected to /agent-workspace');
    await page.waitForTimeout(1500);

    const userToken = await page.evaluate(() => sessionStorage.getItem('access_token'));
    assert(userToken && userToken.length > 20, 'Agent has valid session token');

    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '12_agent_workspace_metro.png') });

    console.log('\n================================================================');
    console.log(`🎉 ALL ACCEPTANCE ASSERTIONS PASSED: ${passedAssertions}/${totalAssertions}`);
    console.log(`📁 Screenshots saved in: ${SCREENSHOT_DIR}`);
    console.log('================================================================\n');

  } catch (err) {
    console.error('❌ Acceptance test encountered error:', err);
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'error_state.png') });
    process.exit(1);
  } finally {
    await browser.close();
  }
})();
