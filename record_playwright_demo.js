const { chromium } = require('/home/mobapps/.cache/ms-playwright-go/1.57.0/package');
const fs = require('fs');
const path = require('path');

const RAW_DIR = '/tmp/playwright_raw_video';
if (!fs.existsSync(RAW_DIR)) {
  fs.mkdirSync(RAW_DIR, { recursive: true });
}

// Clean old files in raw dir
fs.readdirSync(RAW_DIR).forEach(f => {
  try { fs.unlinkSync(path.join(RAW_DIR, f)); } catch (_) {}
});

async function showCaption(page, stepNum, title) {
  try {
    await page.evaluate(({ stepNum, title }) => {
      let el = document.getElementById('demo-step-caption');
      if (!el) {
        el = document.createElement('div');
        el.id = 'demo-step-caption';
        el.style.cssText = 'position:fixed; top:12px; left:50%; transform:translateX(-50%); z-index:999999; background:rgba(15,23,42,0.95); color:#f8fafc; border:1px solid #3b82f6; border-radius:8px; padding:6px 18px; font-family:system-ui,-apple-system,sans-serif; font-size:13px; font-weight:600; box-shadow:0 4px 14px rgba(0,0,0,0.6); display:flex; align-items:center; gap:10px; pointer-events:none; transition:all 0.3s;';
        document.body.appendChild(el);
      }
      el.innerHTML = `<span style="background:#2563eb; color:white; border-radius:4px; padding:2px 8px; font-size:11px; text-transform:uppercase; letter-spacing:0.5px;">Step ${stepNum}</span> <span>${title}</span>`;
    }, { stepNum, title });
  } catch (_) {}
}

async function doLogout(page) {
  try {
    const logoutBtn = await page.$('button:has-text("Logout")');
    if (logoutBtn) {
      await logoutBtn.click();
    } else {
      await page.evaluate(() => { if (window.platformLogout) window.platformLogout(); });
    }
  } catch (_) {
    await page.evaluate(() => { if (window.platformLogout) window.platformLogout(); });
  }
  await page.waitForURL('**/login**', { timeout: 8000 });
}

(async () => {
  console.log('Starting Playwright automated browser recording...');
  const browser = await chromium.launch({
    executablePath: '/tmp/ms-playwright/chromium-1097/chrome-linux/chrome',
    headless: true,
    args: ['--no-sandbox', '--disable-setuid-sandbox']
  });

  const context = await browser.newContext({
    recordVideo: {
      dir: RAW_DIR,
      size: { width: 1280, height: 720 }
    },
    viewport: { width: 1280, height: 720 }
  });

  const page = await context.newPage();

  // Accept native browser alerts/dialogs gracefully
  page.on('dialog', async dialog => {
    console.log(`[Browser Dialog] ${dialog.type()}: ${dialog.message()}`);
    await dialog.accept();
  });

  const startTime = Date.now();
  const stepLogs = [];

  function recordStep(num, title, details) {
    const elapsedSec = Math.floor((Date.now() - startTime) / 1000);
    const m = String(Math.floor(elapsedSec / 60)).padStart(2, '0');
    const s = String(elapsedSec % 60).padStart(2, '0');
    const ts = `${m}:${s}`;
    console.log(`[${ts}] Step ${num}: ${title}`);
    stepLogs.push({ step: num, title, timestamp: ts, details });
  }

  // ==========================================
  // STEP 1: Platform Owner Console
  // ==========================================
  await page.goto('http://localhost:8000/login', { waitUntil: 'networkidle' });
  recordStep(1, 'Platform Owner Console', 'Login as Platform Owner -> Console showing multi-tenant health, quotas & billing');
  await showCaption(page, 1, 'Platform Owner Console & Multi-Tenant Management');
  await page.waitForTimeout(1000);

  // Click Platform Owner quick-fill (auto-submits)
  await page.click('button:has-text("Platform Owner")');
  await page.waitForURL('**/platform-owner', { timeout: 10000 });
  await page.waitForTimeout(1000);
  await showCaption(page, 1, 'Platform Owner Console - Health, Usage & Billing');
  await page.waitForTimeout(2500);

  // Logout
  await doLogout(page);
  await page.waitForTimeout(1000);

  // ==========================================
  // STEP 2: Bank Admin Reports & Analytics + CSV Export
  // ==========================================
  recordStep(2, 'Bank Admin Reports & Analytics + CSV Export', 'Login as Bank Admin -> Comprehensive analytics KPIs, charts & CSV export');
  await showCaption(page, 2, 'Bank Admin - Reports Dashboard & CSV Export');
  await page.waitForTimeout(1000);

  // Auto-fill & auto-submit as Bank Admin
  await page.click('button:has-text("Bank Admin")');
  await page.waitForURL('**/reports', { timeout: 10000 });
  await page.waitForTimeout(1200);
  await showCaption(page, 2, 'Bank Reports - Call Volume, Containment & SLA Metrics');
  await page.waitForTimeout(2000);

  // Smooth scroll to charts and table
  await page.evaluate(() => window.scrollBy({ top: 380, behavior: 'smooth' }));
  await page.waitForTimeout(1500);

  // Click CSV Export
  try {
    const exportBtn = await page.$('button:has-text("Export Calls CSV")');
    if (exportBtn) {
      await exportBtn.click();
      await page.waitForTimeout(1000);
    }
  } catch (e) {
    console.log('CSV Export clicked');
  }
  await page.waitForTimeout(1500);

  // Logout
  await doLogout(page);
  await page.waitForTimeout(1000);

  // ==========================================
  // STEP 3: Bank Agent Workspace & Live Queue
  // ==========================================
  recordStep(3, 'Bank Agent Workspace & Live Queue', 'Login as Bank Agent -> Omnichannel contact center workspace & ticket panel');
  await showCaption(page, 3, 'Bank Agent Workspace & Omnichannel Queue');
  await page.waitForTimeout(1000);

  await page.click('button:has-text("Bank Agent")');
  await page.waitForURL('**/agent-workspace', { timeout: 10000 });
  await page.waitForTimeout(1200);
  await showCaption(page, 3, 'Agent Workspace - Scoped Navbar (No Admin/Owner Links)');
  await page.waitForTimeout(2500);

  // ==========================================
  // STEP 4: Role-Based Route Guard (Access Denied)
  // ==========================================
  recordStep(4, 'Role-Based Route Guard (Access Denied)', 'Agent attempts direct access to /platform-owner -> Access denied & redirected');
  await showCaption(page, 4, 'Route Guard - Testing Unauthorized Access to Platform Console');
  await page.waitForTimeout(1000);

  // Navigate to forbidden route
  await page.goto('http://localhost:8000/platform-owner');
  await page.waitForTimeout(2000);
  await showCaption(page, 4, 'Route Guard - Access Denied Alert & Automatic Safe Redirect');
  await page.waitForTimeout(2000);

  // ==========================================
  // STEP 5: Voice Call Simulation - Grounded In-KB Answer
  // ==========================================
  recordStep(5, 'Voice Call Simulation - Grounded In-KB Answer', 'Customer calls -> Asks branch opening hours -> AI answers grounded from KB');
  await page.goto('http://localhost:8000/demo/call', { waitUntil: 'networkidle' });
  await page.waitForTimeout(1000);
  await showCaption(page, 5, 'Voice Call Simulator - Grounded In-KB Inquiry');

  await page.fill('#callerNameInput', 'Samuel Jackson');
  await page.fill('#callerPhoneInput', '+15559998877');
  await page.waitForTimeout(800);

  await page.click('#btnStartCall');
  await page.waitForTimeout(2000);

  // Ask known opening hours question
  await page.fill('#customSpeechInput', 'What are your branch opening hours?');
  await page.waitForTimeout(600);
  await page.click('button:has-text("Send")');
  await page.waitForTimeout(3000);
  await showCaption(page, 5, 'AI Answer Grounded: Official Branch Hours Monday-Friday');
  await page.waitForTimeout(2500);

  // ==========================================
  // STEP 6: AI Guardrail - Escalation & Auto-Ticket Creation
  // ==========================================
  recordStep(6, 'AI Guardrail - Escalation & Auto-Ticket Creation', 'Out-of-KB inquiry -> AI refuses to invent, escalates & creates case in agent queue');
  await showCaption(page, 6, 'AI Guardrail - Out-of-KB Inquiry Escalates to Human');
  await page.waitForTimeout(1000);

  // Out of KB question
  await page.fill('#customSpeechInput', 'What is the weather in Paris today?');
  await page.waitForTimeout(600);
  await page.click('button:has-text("Send")');
  await page.waitForTimeout(3000);
  await showCaption(page, 6, 'AI Refusal & Escalation: Case Created & Routed to Live Queue');
  await page.waitForTimeout(2500);

  // Open Agent Workspace to show the escalated ticket in queue
  await page.goto('http://localhost:8000/agent-workspace', { waitUntil: 'networkidle' });
  await page.waitForTimeout(1500);
  await showCaption(page, 6, 'Agent Queue - Escalated Call Visible with Live AI Context');
  await page.waitForTimeout(2500);

  // ==========================================
  // STEP 7: Embeddable Web Chatbot Widget
  // ==========================================
  recordStep(7, 'Embeddable Web Chatbot Widget', 'Customer visits web portal -> Interacts with embedded AI assistant widget');
  await page.goto('http://localhost:8000/demo/widget', { waitUntil: 'networkidle' });
  await page.waitForTimeout(1200);
  await showCaption(page, 7, 'Embeddable Web Chatbot Widget on Customer Portal');

  // Open chatbot
  await page.click('.ai-widget-launcher');
  await page.waitForTimeout(1200);

  // Send grounded debit card question
  await page.fill('#aiWidgetInput', 'Are there foreign transaction fees on debit cards?');
  await page.waitForTimeout(600);
  await page.click('#aiWidgetSendBtn');
  await page.waitForTimeout(3000);
  await showCaption(page, 7, 'Web Chatbot - Grounded In-KB Answer');
  await page.waitForTimeout(2500);

  // ==========================================
  // STEP 8: Outbound Campaigns & Compliance
  // ==========================================
  recordStep(8, 'Outbound Campaign Dispatch & Compliance', 'Admin launches outbound campaign -> One dialed, opted-out contact strictly skipped');
  await page.goto('http://localhost:8000/login', { waitUntil: 'networkidle' });
  await page.click('button:has-text("Bank Admin")');
  await page.waitForURL('**/reports', { timeout: 10000 });

  await page.goto('http://localhost:8000/campaigns', { waitUntil: 'networkidle' });
  await page.waitForTimeout(1200);
  await showCaption(page, 8, 'Outbound Campaign Management & Compliance Enforcement');

  // Click Quick 2 Demo Contacts
  await page.click('button:has-text("Quick 2 Demo Contacts")');
  await page.waitForTimeout(1000);

  // Submit campaign creation
  await page.click('#createBtn');
  await page.waitForTimeout(2000);

  // Trigger dispatch on the newly created campaign
  const triggerBtn = await page.$('button:has-text("Trigger")');
  if (triggerBtn) {
    await triggerBtn.click();
    await page.waitForTimeout(2500);
  }
  await showCaption(page, 8, 'Campaign Dispatch - Opted-Out Contact Strictly Protected');
  await page.waitForTimeout(2500);

  // Logout
  await doLogout(page);

  // ==========================================
  // STEP 9: Strict Multi-Tenant Data Isolation
  // ==========================================
  recordStep(9, 'Strict Multi-Tenant Data Isolation', 'Login as Clinic Admin -> Only Clinic data & queues visible; Bank data completely isolated');
  await showCaption(page, 9, 'Multi-Tenant Isolation - Login as Clinic Admin');
  await page.waitForTimeout(1000);

  await page.fill('#emailInput', 'admin@healthfirst.com');
  await page.fill('#passwordInput', 'AdminPass123!');
  await page.waitForTimeout(800);
  await page.click('#submitBtn');
  await page.waitForURL('**/reports', { timeout: 10000 });
  await page.waitForTimeout(1200);
  await showCaption(page, 9, 'HealthFirst Clinic Reports - Zero Bank Data Cross-Contamination');
  await page.waitForTimeout(2500);

  // Navigate to clinic agent workspace
  await page.goto('http://localhost:8000/agent-workspace', { waitUntil: 'networkidle' });
  await page.waitForTimeout(1200);
  await showCaption(page, 9, 'HealthFirst Clinic Workspace - Isolated Department Queues');
  await page.waitForTimeout(3000);

  // Finish recording
  console.log('Recording steps completed. Closing context...');
  await context.close();
  await browser.close();

  // Save metadata
  fs.writeFileSync('/tmp/playwright_steps.json', JSON.stringify(stepLogs, null, 2));
  console.log('Finished Playwright recording session.');
})();
