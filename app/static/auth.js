/**
 * Enterprise AI Voice Platform - Shared Route Guard & RBAC Navigation
 * Enforces authenticated session, role route authorization, token header injection,
 * 401 handling, and dynamic left sidebar from /api/v1/me/navigation with minimalist topbar.
 */
(function () {
  'use strict';

  const ROLE_HOME = {
    platform_owner: '/platform-owner',
    org_admin: '/reports',
    supervisor: '/agent-workspace',
    agent: '/agent-workspace'
  };

  const ROLE_LABELS = {
    platform_owner: 'Platform Owner',
    org_admin: 'Org Admin',
    supervisor: 'Supervisor',
    agent: 'Agent'
  };

  // Route definitions and RBAC rules
  const ROUTE_RULES = [
    {
      paths: ['/platform-owner', '/admin', '/admin-console'],
      allowedRoles: ['platform_owner']
    },
    {
      paths: ['/reports', '/analytics', '/reports/printable', '/demo/printable-report'],
      allowedRoles: ['platform_owner', 'org_admin', 'supervisor']
    },
    {
      paths: ['/campaigns'],
      allowedRoles: ['platform_owner', 'org_admin']
    },
    {
      paths: ['/agent-workspace', '/workspace', '/supervisor', '/demo/agent'],
      allowedRoles: ['platform_owner', 'org_admin', 'supervisor', 'agent']
    },
    {
      paths: ['/demo/call', '/voice/call', '/simulated-call'],
      allowedRoles: ['platform_owner', 'org_admin', 'supervisor', 'agent']
    }
  ];

  const currentPath = window.location.pathname.replace(/\/$/, '') || '/';

  // Do not guard login pages
  if (
    currentPath === '/login' ||
    currentPath === '/platform/login' ||
    currentPath.match(/^\/c\/[^/]+\/login$/)
  ) {
    return;
  }

  // Find if current page is protected
  const matchingRule = ROUTE_RULES.find(rule =>
    rule.paths.some(p => currentPath === p || currentPath.startsWith(p + '/'))
  );

  // Helper: determine the correct login URL to redirect to
  function getLoginUrl(errorParam) {
    const stored = sessionStorage.getItem('login_url');
    const user = (() => { try { return JSON.parse(sessionStorage.getItem('user') || '{}'); } catch (_) { return {}; } })();
    let base;
    if (currentPath.startsWith('/platform') || (user && user.role === 'platform_owner')) {
      base = '/platform/login';
    } else if (stored && stored.startsWith('/c/')) {
      base = stored;
    } else {
      base = stored || '/login';
    }
    return errorParam ? `${base}?error=${errorParam}` : base;
  }

  // Guard check for protected routes
  if (matchingRule) {
    const token = sessionStorage.getItem('access_token');
    const userJson = sessionStorage.getItem('user');

    if (!token || !userJson) {
      sessionStorage.setItem('redirect_after_login', window.location.pathname + window.location.search);
      window.location.replace(getLoginUrl('unauthorized'));
      return;
    }

    let user = null;
    try {
      user = JSON.parse(userJson);
    } catch (e) {
      sessionStorage.clear();
      window.location.replace(getLoginUrl());
      return;
    }

    // Role authorization check
    if (!matchingRule.allowedRoles.includes(user.role)) {
      alert(`Access denied: Your assigned role (${ROLE_LABELS[user.role] || user.role}) is not authorized to access this page.\nRedirecting to your dashboard.`);
      const destination = ROLE_HOME[user.role] || getLoginUrl();
      window.location.replace(destination);
      return;
    }
  }

  // 2. Fetch Interceptor: Attach Authorization Bearer & Handle 401
  if (!window._authFetchIntercepted) {
    window._authFetchIntercepted = true;
    const nativeFetch = window.fetch;

    window.fetch = async function (resource, init) {
      init = init || {};
      const token = sessionStorage.getItem('access_token');

      if (token) {
        if (!init.headers) {
          init.headers = { 'Authorization': `Bearer ${token}` };
        } else if (init.headers instanceof Headers) {
          if (!init.headers.has('Authorization')) {
            init.headers.set('Authorization', `Bearer ${token}`);
          }
        } else if (Array.isArray(init.headers)) {
          const hasAuth = init.headers.some(([k]) => k.toLowerCase() === 'authorization');
          if (!hasAuth) {
            init.headers.push(['Authorization', `Bearer ${token}`]);
          }
        } else if (typeof init.headers === 'object') {
          const hasAuth = Object.keys(init.headers).some(k => k.toLowerCase() === 'authorization');
          if (!hasAuth) {
            init.headers['Authorization'] = `Bearer ${token}`;
          }
        }
      }

      const response = await nativeFetch(resource, init);

      const reqUrl = typeof resource === 'string' ? resource : (resource ? (resource.url || '') : '');
      if (response.status === 401 && !reqUrl.includes('/auth/login') &&
          !window.location.pathname.startsWith('/login') &&
          !window.location.pathname.startsWith('/platform/login') &&
          !window.location.pathname.match(/^\/c\/[^/]+\/login$/)) {
        console.warn('API returned 401 Unauthorized. Clearing session and redirecting to login.');
        const loginUrl = sessionStorage.getItem('login_url') || '/login';
        sessionStorage.clear();
        window.location.replace(`${loginUrl}?error=session_expired`);
      }

      return response;
    };
  }

  // 3. Inject Left Sidebar and Minimal Top Bar
  async function injectNavigation() {
    if (document.getElementById('platform-sidebar')) return;

    const token = sessionStorage.getItem('access_token');
    const userJson = sessionStorage.getItem('user');
    if (!token && !userJson) return;

    let navData = null;
    try {
      const res = await fetch('/api/v1/me/navigation', {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) {
        navData = await res.json();
      }
    } catch (e) {
      console.warn("Could not load /api/v1/me/navigation", e);
    }

    let user = {};
    try { user = JSON.parse(userJson || '{}'); } catch (_) {}

    const role = (navData && navData.role) || user.role || 'agent';
    const roleLabel = (navData && navData.role_label) || ROLE_LABELS[role] || role;
    const orgName = (navData && navData.organisation_name) || user.organisation_name || (role === 'platform_owner' ? 'Global Platform' : 'Organisation');
    const fullName = (navData && navData.full_name) || user.full_name || user.email || 'User';
    const items = (navData && navData.items) || [];
    const isDemo = navData ? navData.demo_mode : false;

    // Show/hide legacy selectors
    const roleSelectors = document.querySelectorAll('#tenantSelect, #roleSelect, .tenant-select-group');
    roleSelectors.forEach(el => {
      el.style.display = isDemo ? 'inline-block' : 'none';
    });
    const repTenantSel = document.getElementById('tenant-select');
    if (repTenantSel) {
      if (role === 'platform_owner') {
        repTenantSel.style.display = 'inline-block';
        const wrap = document.getElementById('companySwitcherWrap');
        if (wrap) wrap.style.display = 'inline-flex';
      } else {
        repTenantSel.style.display = isDemo ? 'inline-block' : 'none';
      }
    }

    // Navigation Styles (Sidebar + Minimal Topbar)
    if (!document.getElementById('platform-nav-styles')) {
      const styleEl = document.createElement('style');
      styleEl.id = 'platform-nav-styles';
      styleEl.textContent = `
        :root {
          --platform-sidebar-width: 240px;
          --platform-topbar-height: 52px;
        }

        body {
          margin-left: var(--platform-sidebar-width) !important;
          padding-top: var(--platform-topbar-height) !important;
          box-sizing: border-box !important;
          transition: margin-left 0.25s ease;
        }

        /* Minimal Fixed Top Bar */
        #platform-topbar {
          position: fixed;
          top: 0;
          left: var(--platform-sidebar-width);
          right: 0;
          height: var(--platform-topbar-height);
          background: #090e1a;
          border-bottom: 1px solid #1e293b;
          display: flex;
          align-items: center;
          justify-content: space-between;
          padding: 0 20px;
          z-index: 99990;
          font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
          box-sizing: border-box;
          transition: left 0.25s ease;
        }

        .topbar-mobile-toggle {
          display: none;
          background: none;
          border: none;
          color: #94a3b8;
          font-size: 20px;
          cursor: pointer;
          padding: 6px;
          border-radius: 6px;
        }
        .topbar-mobile-toggle:hover {
          color: #fff;
          background: #1e293b;
        }

        .topbar-brand-mobile {
          display: none;
          font-size: 13px;
          font-weight: 700;
          color: #fff;
        }

        .topbar-right-actions {
          display: flex;
          align-items: center;
          gap: 12px;
          margin-left: auto;
        }

        .topbar-org-pill {
          display: flex;
          align-items: center;
          gap: 6px;
          font-size: 12px;
          color: #94a3b8;
          background: #111827;
          padding: 5px 10px;
          border-radius: 6px;
          border: 1px solid #1f293d;
          max-width: 200px;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
        }

        .topbar-user-pill {
          font-size: 12px;
          font-weight: 600;
          color: #f1f5f9;
          display: flex;
          align-items: center;
          gap: 6px;
        }

        .topbar-role-badge {
          font-size: 10px;
          font-weight: 700;
          padding: 3px 8px;
          border-radius: 4px;
          text-transform: uppercase;
          letter-spacing: 0.4px;
        }
        .topbar-role-platform_owner {
          background: rgba(139, 92, 246, 0.25);
          color: #c084fc;
          border: 1px solid rgba(139, 92, 246, 0.4);
        }
        .topbar-role-org_admin {
          background: rgba(59, 130, 246, 0.25);
          color: #93c5fd;
          border: 1px solid rgba(59, 130, 246, 0.4);
        }
        .topbar-role-supervisor {
          background: rgba(245, 158, 11, 0.25);
          color: #fcd34d;
          border: 1px solid rgba(245, 158, 11, 0.4);
        }
        .topbar-role-agent {
          background: rgba(16, 185, 129, 0.25);
          color: #6ee7b7;
          border: 1px solid rgba(16, 185, 129, 0.4);
        }

        .topbar-btn-logout {
          background: rgba(239, 68, 68, 0.15);
          border: 1px solid rgba(239, 68, 68, 0.35);
          color: #fca5a5;
          font-size: 11px;
          font-weight: 600;
          padding: 5px 10px;
          border-radius: 6px;
          cursor: pointer;
          display: flex;
          align-items: center;
          gap: 4px;
          transition: all 0.15s;
        }
        .topbar-btn-logout:hover {
          background: rgba(239, 68, 68, 0.3);
          color: #fff;
        }

        /* Left Fixed Sidebar */
        #platform-sidebar {
          position: fixed;
          top: 0;
          left: 0;
          bottom: 0;
          width: var(--platform-sidebar-width);
          background: #0b1120;
          border-right: 1px solid #1e293b;
          display: flex;
          flex-direction: column;
          z-index: 99995;
          font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
          box-sizing: border-box;
          transition: transform 0.25s ease;
        }

        .sidebar-header {
          height: var(--platform-topbar-height);
          display: flex;
          align-items: center;
          gap: 10px;
          padding: 0 16px;
          border-bottom: 1px solid #1e293b;
          box-sizing: border-box;
        }

        .sidebar-brand-badge {
          background: linear-gradient(135deg, #2563eb, #7c3aed);
          padding: 3px 7px;
          border-radius: 5px;
          font-size: 10px;
          font-weight: 800;
          color: #fff;
          letter-spacing: 0.5px;
        }

        .sidebar-brand-text {
          font-size: 13px;
          font-weight: 700;
          color: #f8fafc;
        }

        .sidebar-nav-list {
          flex: 1;
          overflow-y: auto;
          padding: 14px 10px;
          display: flex;
          flex-direction: column;
          gap: 4px;
        }

        .sidebar-nav-item {
          display: flex;
          align-items: center;
          gap: 10px;
          padding: 9px 12px;
          border-radius: 8px;
          color: #94a3b8;
          text-decoration: none;
          font-size: 13px;
          font-weight: 500;
          transition: all 0.15s ease;
        }

        .sidebar-nav-item:hover {
          color: #fff;
          background: #1e293b;
        }

        .sidebar-nav-item.active {
          color: #fff;
          background: rgba(37, 99, 235, 0.2);
          border: 1px solid rgba(37, 99, 235, 0.4);
          font-weight: 600;
        }

        .sidebar-nav-icon {
          font-size: 16px;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          width: 20px;
        }

        .sidebar-overlay {
          display: none;
          position: fixed;
          top: 0; left: 0; right: 0; bottom: 0;
          background: rgba(0, 0, 0, 0.6);
          backdrop-filter: blur(2px);
          z-index: 99992;
        }

        /* Mobile Collapsible rules */
        @media (max-width: 768px) {
          body {
            margin-left: 0 !important;
          }
          #platform-topbar {
            left: 0;
          }
          .topbar-mobile-toggle {
            display: inline-flex;
          }
          .topbar-brand-mobile {
            display: inline-block;
          }
          #platform-sidebar {
            transform: translateX(-100%);
          }
          #platform-sidebar.open {
            transform: translateX(0);
          }
          .sidebar-overlay.open {
            display: block;
          }
        }
      `;
      document.head.appendChild(styleEl);
    }

    // Build Sidebar DOM
    const sidebar = document.createElement('aside');
    sidebar.id = 'platform-sidebar';

    const currentHash = (window.location.hash || '').replace('#', '');
    const navItemsHtml = items.map(item => {
      const parts = item.path.split('#');
      const itemUrl = parts[0];
      const itemHash = parts[1];

      let isActive = false;
      if (itemHash) {
        if (currentPath === itemUrl) {
          if (currentHash) {
            isActive = (currentHash === itemHash) || 
                       (currentHash === 'overview' && itemHash === 'dashboard') ||
                       (currentHash === 'health' && itemHash === 'system');
          } else {
            isActive = (itemHash === 'overview' || itemHash === 'dashboard');
          }
        }
      } else {
        isActive = (currentPath === itemUrl);
      }

      const icon = item.icon ? `<span class="sidebar-nav-icon">${item.icon}</span>` : '<span class="sidebar-nav-icon">📄</span>';
      return `
        <a href="${item.path}" class="sidebar-nav-item ${isActive ? 'active' : ''}" data-path="${item.path}">
          ${icon}
          <span>${item.title}</span>
        </a>
      `;
    }).join('');

    sidebar.innerHTML = `
      <div class="sidebar-header">
        <span class="sidebar-brand-badge">VOICE 2.0</span>
        <span class="sidebar-brand-text">Contact Center</span>
      </div>
      <nav class="sidebar-nav-list" id="platform-sidebar-nav">
        ${navItemsHtml}
      </nav>
    `;

    // Overlay for mobile
    const overlay = document.createElement('div');
    overlay.className = 'sidebar-overlay';
    overlay.id = 'platform-sidebar-overlay';
    overlay.onclick = () => {
      sidebar.classList.remove('open');
      overlay.classList.remove('open');
    };

    // Build Topbar DOM
    const topbar = document.createElement('header');
    topbar.id = 'platform-topbar';
    topbar.innerHTML = `
      <div style="display:flex; align-items:center; gap:10px;">
        <button type="button" class="topbar-mobile-toggle" id="sidebar-toggle-btn" aria-label="Toggle navigation">
          ☰
        </button>
        <span class="topbar-brand-mobile">Voice 2.0</span>
      </div>
      <div class="topbar-right-actions">
        <div class="topbar-org-pill" title="Current Organisation: ${orgName}">
          <span>🏢</span>
          <span>${orgName}</span>
        </div>
        <div class="topbar-user-pill" title="Signed in user: ${fullName}">
          <span>👤</span>
          <span>${fullName}</span>
        </div>
        <span class="topbar-role-badge topbar-role-${role}">${roleLabel}</span>
        <button type="button" class="topbar-btn-logout" onclick="window.platformLogout()" title="Sign out and return to login">
          <span>🚪</span>
          <span>Logout</span>
        </button>
      </div>
    `;

    document.body.prepend(overlay);
    document.body.prepend(sidebar);
    document.body.prepend(topbar);

    // Toggle button handler
    const toggleBtn = document.getElementById('sidebar-toggle-btn');
    if (toggleBtn) {
      toggleBtn.onclick = () => {
        const isOpen = sidebar.classList.toggle('open');
        overlay.classList.toggle('open', isOpen);
      };
    }

    // Click handler for sidebar navigation items to handle in-page switching instantly
    sidebar.addEventListener('click', (e) => {
      const link = e.target.closest('.sidebar-nav-item');
      if (!link) return;
      const href = link.getAttribute('href') || '';
      const dataPath = link.getAttribute('data-path') || href;
      const [targetPage, targetHash] = dataPath.split('#');

      const normCurrent = window.location.pathname.replace(/\/$/, '') || '/';
      const normTarget = (targetPage || '').replace(/\/$/, '') || '/';

      if (normCurrent === normTarget) {
        if (targetHash) {
          e.preventDefault();
          window.location.hash = '#' + targetHash;
          if (typeof window.switchView === 'function') {
            window.switchView(targetHash);
          } else if (typeof window.switchTab === 'function') {
            window.switchTab(targetHash);
          }
          document.querySelectorAll('#platform-sidebar-nav .sidebar-nav-item').forEach(el => el.classList.remove('active'));
          link.classList.add('active');
        }
      }
    });

    // Hash change handler to update active link in sidebar and trigger view switch
    window.addEventListener('hashchange', () => {
      const newHash = (window.location.hash || '').replace('#', '');
      document.querySelectorAll('#platform-sidebar-nav .sidebar-nav-item').forEach(link => {
        const p = link.getAttribute('data-path') || '';
        const parts = p.split('#');
        const itemHash = parts[1];
        if (itemHash) {
          if (newHash === itemHash || (newHash === 'overview' && itemHash === 'dashboard') || (newHash === 'health' && itemHash === 'system')) {
            link.classList.add('active');
          } else {
            link.classList.remove('active');
          }
        }
      });
      if (typeof window.switchView === 'function') {
        window.switchView(newHash);
      } else if (typeof window.switchTab === 'function') {
        window.switchTab(newHash);
      }
      // Close mobile sidebar on link click
      sidebar.classList.remove('open');
      overlay.classList.remove('open');
    });

    // Role-based initial view dispatch: safely dispatch as soon as switchView is ready
    function dispatchInitialWorkspaceView() {
      if (!window.location.pathname.startsWith('/agent-workspace')) return;
      const initialHash = (window.location.hash || '').replace('#', '').trim();
      let defaultView = 'workspace';
      if (role === 'org_admin') defaultView = 'team';
      else if (role === 'supervisor') defaultView = 'dashboard';
      const targetView = initialHash || defaultView;

      if (typeof window.switchView === 'function') {
        window.switchView(targetView);
      } else {
        let attempts = 0;
        const interval = setInterval(() => {
          attempts++;
          if (typeof window.switchView === 'function') {
            clearInterval(interval);
            window.switchView(targetView);
          } else if (attempts > 30) {
            clearInterval(interval);
          }
        }, 50);
      }
    }
    dispatchInitialWorkspaceView();
  }

  window.platformLogout = function () {
    const loginUrl = sessionStorage.getItem('login_url') || '/login';
    sessionStorage.clear();
    window.location.replace(loginUrl);
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', injectNavigation);
  } else {
    injectNavigation();
  }
})();
