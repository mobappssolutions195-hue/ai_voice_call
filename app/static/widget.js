/**
 * Embeddable Multi-Tenant AI Chat Widget
 * Usage:
 *   <script src="http://localhost:8000/widget.js" data-org="meridian-bank"></script>
 * Supports:
 *   - Any third-party HTML website
 *   - Custom organization branding (color, logo, title)
 *   - Grounded RAG Knowledge Base answering
 *   - Automatic human escalation and ticket creation
 */
(function() {
  'use strict';

  // 1. Resolve host and organisation identifier
  const currentScript = document.currentScript || (function() {
    const scripts = document.getElementsByTagName('script');
    return scripts[scripts.length - 1];
  })();

  const scriptSrc = currentScript ? currentScript.src : '';
  let baseUrl = '';
  try {
    const urlObj = new URL(scriptSrc, window.location.href);
    baseUrl = urlObj.origin;
  } catch (e) {
    baseUrl = window.location.origin;
  }

  // Get org from data-org, data-org-id, or query param
  let orgIdentifier = currentScript.getAttribute('data-org') || 
                      currentScript.getAttribute('data-org-id') || 
                      currentScript.getAttribute('data-org-slug') || 
                      'meridian-bank';

  // 2. State
  let widgetConfig = null;
  let sessionToken = null;
  let isOpen = false;

  // 3. Inject Styles
  const styleEl = document.createElement('style');
  styleEl.textContent = `
    .ai-widget-launcher {
      position: fixed;
      bottom: 24px;
      right: 24px;
      width: 60px;
      height: 60px;
      border-radius: 50%;
      box-shadow: 0 4px 20px rgba(0, 0, 0, 0.25);
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      z-index: 999990;
      transition: transform 0.2s cubic-bezier(0.34, 1.56, 0.64, 1);
      border: none;
      outline: none;
    }
    .ai-widget-launcher:hover {
      transform: scale(1.08);
    }
    .ai-widget-launcher svg {
      width: 28px;
      height: 28px;
      fill: #ffffff;
      transition: transform 0.2s;
    }

    .ai-widget-window {
      position: fixed;
      bottom: 96px;
      right: 24px;
      width: 380px;
      height: 540px;
      max-width: calc(100vw - 32px);
      max-height: calc(100vh - 120px);
      background: #ffffff;
      border-radius: 16px;
      box-shadow: 0 10px 40px rgba(0, 0, 0, 0.2);
      display: none;
      flex-direction: column;
      overflow: hidden;
      z-index: 999999;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      border: 1px solid rgba(0,0,0,0.08);
      animation: aiWidgetSlideUp 0.25s cubic-bezier(0.16, 1, 0.3, 1);
    }
    @keyframes aiWidgetSlideUp {
      from { opacity: 0; transform: translateY(16px); }
      to { opacity: 1; transform: translateY(0); }
    }

    .ai-widget-header {
      padding: 16px;
      color: #ffffff;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }
    .ai-widget-header-brand {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .ai-widget-logo {
      width: 36px;
      height: 36px;
      border-radius: 50%;
      background: rgba(255, 255, 255, 0.2);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 18px;
    }
    .ai-widget-title {
      font-size: 15px;
      font-weight: 700;
      line-height: 1.2;
    }
    .ai-widget-tagline {
      font-size: 11px;
      opacity: 0.85;
    }
    .ai-widget-close-btn {
      background: transparent;
      border: none;
      color: #ffffff;
      font-size: 20px;
      cursor: pointer;
      opacity: 0.8;
      padding: 4px;
    }
    .ai-widget-close-btn:hover { opacity: 1; }

    .ai-widget-feed {
      flex: 1;
      padding: 16px;
      overflow-y: auto;
      background: #f8fafc;
      display: flex;
      flex-direction: column;
      gap: 12px;
      font-size: 13.5px;
    }
    .ai-widget-msg {
      max-width: 82%;
      padding: 10px 14px;
      border-radius: 12px;
      line-height: 1.45;
      word-break: break-word;
    }
    .ai-widget-msg-ai {
      align-self: flex-start;
      background: #ffffff;
      color: #1e293b;
      box-shadow: 0 1px 3px rgba(0,0,0,0.06);
      border-bottom-left-radius: 2px;
    }
    .ai-widget-msg-user {
      align-self: flex-end;
      color: #ffffff;
      border-bottom-right-radius: 2px;
    }
    .ai-widget-esc-badge {
      background: #fef2f2;
      border: 1px solid #fecaca;
      color: #b91c1c;
      padding: 8px 10px;
      border-radius: 8px;
      font-size: 12px;
      line-height: 1.35;
      align-self: center;
      text-align: center;
    }

    .ai-widget-typing {
      display: none;
      align-self: flex-start;
      padding: 8px 12px;
      background: #ffffff;
      border-radius: 12px;
      box-shadow: 0 1px 3px rgba(0,0,0,0.06);
      font-size: 11px;
      color: #64748b;
    }

    .ai-widget-footer {
      padding: 12px;
      background: #ffffff;
      border-top: 1px solid #e2e8f0;
      display: flex;
      gap: 8px;
    }
    .ai-widget-input {
      flex: 1;
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      padding: 9px 12px;
      font-size: 13px;
      outline: none;
      font-family: inherit;
    }
    .ai-widget-input:focus {
      border-color: #2563eb;
    }
    .ai-widget-send-btn {
      color: #ffffff;
      border: none;
      padding: 0 16px;
      border-radius: 8px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
    }
  `;
  document.head.appendChild(styleEl);

  // 4. Create DOM elements
  const launcherBtn = document.createElement('button');
  launcherBtn.className = 'ai-widget-launcher';
  launcherBtn.style.backgroundColor = '#2563eb';
  launcherBtn.innerHTML = `
    <svg viewBox="0 0 24 24">
      <path d="M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2z"/>
    </svg>
  `;

  const chatWindow = document.createElement('div');
  chatWindow.className = 'ai-widget-window';
  chatWindow.innerHTML = `
    <div class="ai-widget-header" id="aiWidgetHeader" style="background-color: #2563eb;">
      <div class="ai-widget-header-brand">
        <div class="ai-widget-logo" id="aiWidgetLogo">🤖</div>
        <div>
          <div class="ai-widget-title" id="aiWidgetTitle">Customer Support</div>
          <div class="ai-widget-tagline" id="aiWidgetTagline">AI Knowledge Assistant</div>
        </div>
      </div>
      <button class="ai-widget-close-btn" id="aiWidgetClose">&times;</button>
    </div>

    <div class="ai-widget-feed" id="aiWidgetFeed">
      <!-- Messages appear here -->
      <div class="ai-widget-typing" id="aiWidgetTyping">AI is typing...</div>
    </div>

    <div class="ai-widget-footer">
      <input type="text" class="ai-widget-input" id="aiWidgetInput" placeholder="Type your question..." />
      <button class="ai-widget-send-btn" id="aiWidgetSendBtn" style="background-color: #2563eb;">Send</button>
    </div>
  `;

  document.body.appendChild(launcherBtn);
  document.body.appendChild(chatWindow);

  // 5. Initialize config & session
  async function initWidget() {
    try {
      const res = await fetch(`${baseUrl}/api/v1/chat/widget/config?org=${encodeURIComponent(orgIdentifier)}`);
      if (!res.ok) return;

      widgetConfig = await res.json();
      const primaryColor = widgetConfig.branding.primary_color || '#2563eb';

      // Apply branding
      launcherBtn.style.backgroundColor = primaryColor;
      document.getElementById('aiWidgetHeader').style.backgroundColor = primaryColor;
      document.getElementById('aiWidgetSendBtn').style.backgroundColor = primaryColor;
      document.getElementById('aiWidgetTitle').textContent = widgetConfig.name;
      document.getElementById('aiWidgetTagline').textContent = widgetConfig.branding.tagline || 'AI Assistant';

      // Start Session
      const sessRes = await fetch(`${baseUrl}/api/v1/chat/widget/session`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ org: orgIdentifier, customer_name: 'Website Visitor' })
      });
      if (sessRes.ok) {
        const sessData = await sessRes.json();
        sessionToken = sessData.session_token;
        appendMessage('ai', sessData.greeting_message || widgetConfig.greeting_message);
      }
    } catch (err) {
      console.warn('AI Chat Widget init error:', err);
    }
  }

  // 6. Send message
  async function sendMessage() {
    const input = document.getElementById('aiWidgetInput');
    const text = input.value.trim();
    if (!text || !sessionToken) return;

    input.value = '';
    appendMessage('user', text);
    showTyping(true);

    try {
      const res = await fetch(`${baseUrl}/api/v1/chat/widget/message`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_token: sessionToken,
          content: text
        })
      });

      showTyping(false);
      if (!res.ok) throw new Error(await res.text());

      const data = await res.json();
      appendMessage('ai', data.answer);

      if (data.is_escalated && data.ticket_number) {
        appendEscalationNotice(data.ticket_number);
      }
    } catch (err) {
      showTyping(false);
      appendMessage('ai', 'I apologize, but I am currently having trouble connecting to support. Please try again.');
    }
  }

  function appendMessage(sender, text) {
    const feed = document.getElementById('aiWidgetFeed');
    const typing = document.getElementById('aiWidgetTyping');
    const msg = document.createElement('div');
    msg.className = `ai-widget-msg ai-widget-msg-${sender}`;
    if (sender === 'user') {
      msg.style.backgroundColor = widgetConfig ? widgetConfig.branding.primary_color : '#2563eb';
    }
    msg.textContent = text;
    feed.insertBefore(msg, typing);
    feed.scrollTop = feed.scrollHeight;
  }

  function appendEscalationNotice(ticketNum) {
    const feed = document.getElementById('aiWidgetFeed');
    const typing = document.getElementById('aiWidgetTyping');
    const div = document.createElement('div');
    div.className = 'ai-widget-esc-badge';
    div.innerHTML = `⚠️ <strong>Human Escalation Triggered</strong><br>Case ticket <strong>${ticketNum}</strong> created for our team.`;
    feed.insertBefore(div, typing);
    feed.scrollTop = feed.scrollHeight;
  }

  function showTyping(show) {
    const typing = document.getElementById('aiWidgetTyping');
    typing.style.display = show ? 'block' : 'none';
    const feed = document.getElementById('aiWidgetFeed');
    feed.scrollTop = feed.scrollHeight;
  }

  // 7. Event Listeners
  launcherBtn.addEventListener('click', () => {
    isOpen = !isOpen;
    chatWindow.style.display = isOpen ? 'flex' : 'none';
    if (isOpen) {
      document.getElementById('aiWidgetInput').focus();
    }
  });

  document.getElementById('aiWidgetClose').addEventListener('click', () => {
    isOpen = false;
    chatWindow.style.display = 'none';
  });

  document.getElementById('aiWidgetSendBtn').addEventListener('click', sendMessage);
  document.getElementById('aiWidgetInput').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') sendMessage();
  });

  // Start initialization
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initWidget);
  } else {
    initWidget();
  }
})();

