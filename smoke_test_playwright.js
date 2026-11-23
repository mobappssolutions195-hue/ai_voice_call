/**
 * Playwright Full Role Smoke Test & Feature Acceptance Verification
 * Tests every role, landing page, Reports data, CSV Export without logout,
 * Widget chat (greeting, lost card, escalation ticket), and route protection.
 */
const { chromium } = require('/home/mobapps/.cache/ms-playwright-go/1.57.0/package');

(async () => {
  console.log('🚀 Starting Playwright Full Role Smoke Test...');

  const browser = await chromium.launch({
    executablePath: '/tmp/ms-playwright/chromium-1097/chrome-linux/chrome',
    headless: true,
    args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage']
  });

  let totalTests = 0;
  let passedTests = 0;

  function assert(condition, message) {
    totalTests++;
    if (!condition) {
      console.error(`❌ FAILED: ${message}`);
      throw new Error(`Assertion failed: ${message}`);
    }
    passedTests++;
    console.log(`✅ PASSED: ${message}`);
  }

  // -------------------------------------------------------------
  // TEST 1: Role Logins & Correct Landing Page Redirection
  // -------------------------------------------------------------
  console.log('\n--- TEST SUITE 1: Role Logins & Redirection Mapping ---');
  const roleTestCases = [
    { name: 'Platform Owner', email: 'owner@callcentre.platform', pass: 'OwnerPass123!', expectedPath: '/platform-owner' },
    { name: 'Bank Admin', email: 'admin@meridianbank.com', pass: 'AdminPass123!', expectedPath: '/reports' },
    { name: 'Bank Supervisor', email: 'supervisor@meridianbank.com', pass: 'SuperPass123!', expectedPath: '/agent-workspace' },
    { name: 'Bank Agent', email: 'agent.john@meridianbank.com', pass: 'AgentPass123!', expectedPath: '/agent-workspace' },
    { name: 'Clinic Admin', email: 'admin@healthfirst.com', pass: 'AdminPass123!', expectedPath: '/reports' }
  ];

  for (const tc of roleTestCases) {
    const context = await browser.newContext();
    const page = await context.newPage();
    await page.goto('http://localhost:8000/login', { waitUntil: 'networkidle' });

    await page.fill('#emailInput', tc.email);
    await page.fill('#passwordInput', tc.pass);
    await page.click('#submitBtn');

    await page.waitForURL(`**${tc.expectedPath}*`, { timeout: 10000 });
    const currentUrl = page.url();
    assert(currentUrl.includes(tc.expectedPath), `${tc.name} redirected to ${tc.expectedPath} (actual: ${currentUrl})`);

    // Verify token stored in sessionStorage
    const token = await page.evaluate(() => sessionStorage.getItem('access_token'));
    assert(token && token.length > 20, `${tc.name} received valid JWT access token`);

    await context.close();
  }

  // -------------------------------------------------------------
  // TEST 2: Clinic Admin Acceptance & Tenant Isolation
  // -------------------------------------------------------------
  console.log('\n--- TEST SUITE 2: Clinic Admin Acceptance & Reports Isolation ---');
  {
    const context = await browser.newContext();
    const page = await context.newPage();
    await page.goto('http://localhost:8000/login', { waitUntil: 'networkidle' });

    await page.fill('#emailInput', 'admin@healthfirst.com');
    await page.fill('#passwordInput', 'AdminPass123!');
    await page.click('#submitBtn');
    await page.waitForURL('**/reports', { timeout: 10000 });

    await page.waitForTimeout(1500);

    // Verify tenant badge shows HealthFirst Clinic (case-insensitive check)
    const badgeText = await page.innerText('#tenant-badge');
    assert(badgeText.toLowerCase().includes('healthfirst'), `Reports badge displays Clinic name: '${badgeText}'`);

    // Verify tenant-select dropdown is hidden for non-owner
    const selectDisplay = await page.evaluate(() => {
      const el = document.getElementById('tenant-select');
      return el ? window.getComputedStyle(el).display : 'none';
    });
    assert(selectDisplay === 'none', `Tenant selector dropdown is hidden for non-owner (display: ${selectDisplay})`);

    // Verify reports data is non-empty
    const totalCalls = await page.innerText('#kpi-calls');
    assert(totalCalls !== '--' && totalCalls !== '', `Reports displays non-empty metrics (Total Calls: ${totalCalls})`);

    // Verify CSV Export works and DOES NOT log user out
    let downloadedFilename = null;
    page.on('download', download => {
      downloadedFilename = download.suggestedFilename();
    });

    const exportBtn = await page.$('button:has-text("Export Calls CSV")');
    assert(exportBtn !== null, 'Found Export Calls CSV button');
    await exportBtn.click();
    await page.waitForTimeout(2000);

    // Confirm user is still on /reports, not kicked out to /login
    const postExportUrl = page.url();
    assert(postExportUrl.includes('/reports'), `User remains on /reports after CSV export (Not logged out)`);

    // Verify downloaded filename format tickets_<organisation>.csv or calls_<organisation>.csv
    if (downloadedFilename) {
      assert(downloadedFilename.includes('calls_') && downloadedFilename.endsWith('.csv'), `Downloaded file named correctly: ${downloadedFilename}`);
    } else {
      console.log('ℹ️ Browser handled blob download internally');
    }

    await context.close();
  }

  // -------------------------------------------------------------
  // TEST 3: Route Protection & Access Denied Redirect
  // -------------------------------------------------------------
  console.log('\n--- TEST SUITE 3: Route Protection & Access Denied ---');
  {
    const context = await browser.newContext();
    const page = await context.newPage();

    let dialogMessage = null;
    page.on('dialog', async dialog => {
      dialogMessage = dialog.message();
      await dialog.accept();
    });

    // Log in as Agent
    await page.goto('http://localhost:8000/login', { waitUntil: 'networkidle' });
    await page.fill('#emailInput', 'agent.john@meridianbank.com');
    await page.fill('#passwordInput', 'AgentPass123!');
    await page.click('#submitBtn');
    await page.waitForURL('**/agent-workspace', { timeout: 10000 });

    // Attempt direct access to platform owner console
    await page.goto('http://localhost:8000/platform-owner', { waitUntil: 'networkidle' });
    await page.waitForTimeout(1500);

    assert(dialogMessage && dialogMessage.includes('Access denied'), `Access denied alert triggered: '${dialogMessage}'`);

    // Verify redirected back to agent home
    await page.waitForURL('**/agent-workspace', { timeout: 5000 });
    assert(page.url().includes('/agent-workspace'), `Agent safely redirected back to workspace`);

    await context.close();
  }

  // -------------------------------------------------------------
  // TEST 4: Embeddable Web Chat Widget Full Flow
  // -------------------------------------------------------------
  console.log('\n--- TEST SUITE 4: Embeddable Chat Widget Acceptance ---');
  {
    const context = await browser.newContext();
    const page = await context.newPage();

    await page.goto('http://localhost:8000/demo/widget', { waitUntil: 'networkidle' });
    await page.waitForTimeout(1000);

    // Open chat widget
    const launcher = await page.$('.ai-widget-launcher');
    assert(launcher !== null, 'Chat widget launcher button rendered');
    await launcher.click();
    await page.waitForTimeout(1000);

    // Verify greeting is shown
    const greetingMsg = await page.innerText('.ai-widget-msg-ai');
    assert(greetingMsg && greetingMsg.includes('Meridian Trust Bank'), `Greeting displayed: '${greetingMsg}'`);

    // Ask grounded lost card question
    await page.fill('#aiWidgetInput', 'What should I do if I lost my debit card?');
    await page.click('#aiWidgetSendBtn');
    await page.waitForTimeout(2500);

    const msgs = await page.$$eval('.ai-widget-msg-ai', els => els.map(e => e.innerText));
    const lastAnswer = msgs[msgs.length - 1];
    assert(lastAnswer && (lastAnswer.toLowerCase().includes('freeze') || lastAnswer.toLowerCase().includes('card')), `Widget answered lost card question from KB: '${lastAnswer}'`);

    // Ask to speak to a human agent -> Verify escalation & ticket number
    await page.fill('#aiWidgetInput', 'I want to talk to a human agent');
    await page.click('#aiWidgetSendBtn');
    await page.waitForTimeout(2500);

    const escBadge = await page.$('.ai-widget-esc-badge');
    assert(escBadge !== null, 'Escalation notice badge appeared on screen');
    const badgeContent = await page.innerText('.ai-widget-esc-badge');
    assert(badgeContent.includes('Case ticket') || badgeContent.includes('TC-'), `Escalation badge shows ticket number: '${badgeContent}'`);

    await context.close();
  }

  // -------------------------------------------------------------
  // TEST 5: Campaigns Create & Dispatch
  // -------------------------------------------------------------
  console.log('\n--- TEST SUITE 5: Campaigns Flow & Completed Button State ---');
  {
    const context = await browser.newContext();
    const page = await context.newPage();

    // Log in as Bank Admin
    await page.goto('http://localhost:8000/login', { waitUntil: 'networkidle' });
    await page.fill('#emailInput', 'admin@meridianbank.com');
    await page.fill('#passwordInput', 'AdminPass123!');
    await page.click('#submitBtn');
    await page.waitForURL('**/reports', { timeout: 10000 });

    await page.goto('http://localhost:8000/campaigns', { waitUntil: 'networkidle' });
    await page.waitForTimeout(1000);

    // Populate contacts
    await page.click('button:has-text("Quick 2 Demo Contacts")');
    await page.waitForTimeout(500);

    // Create campaign - MUST NOT auto-dispatch
    await page.click('#createBtn');
    await page.waitForTimeout(1500);

    // Check Trigger button
    const triggerBtn = await page.$('button:has-text("Trigger")');
    assert(triggerBtn !== null, 'Trigger button is available after creation (No premature auto-dispatch)');

    // Trigger the campaign
    await triggerBtn.click();
    await page.waitForTimeout(2000);

    // Verify results panel visible with non-zero counts
    const dialed = await page.innerText('#resDialed');
    assert(dialed === '1' || dialed === '2', `Campaign results dialed count visible: ${dialed}`);

    // Verify Trigger button is now disabled for completed campaign
    const completedBtn = await page.$('button:has-text("Completed")');
    assert(completedBtn !== null, 'Trigger button updated to disabled Completed state');

    await context.close();
  }

  console.log(`\n=============================================================`);
  console.log(`🎉 ALL ${passedTests}/${totalTests} PLAYWRIGHT SMOKE TESTS PASSED CLEANLY!`);
  console.log(`=============================================================\n`);

  await browser.close();
  process.exit(0);
})().catch(err => {
  console.error('\n❌ Playwright smoke test failed:', err);
  process.exit(1);
});

