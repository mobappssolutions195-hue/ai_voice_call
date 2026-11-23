/**
 * Enterprise AI Voice Platform - Shared Route Guard & RBAC Navbar
 * Enforces authenticated session, role route authorization, token header injection,
 * 401 handling, and dynamic role-based top navigation.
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
      allowedRoles: ['platform_owner', 'org_admin']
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

  // 3. Inject Universal Top Navigation Bar on DOM ready from /api/v1/me/navigation
  async function injectNavbar() {
    if (document.getElementById('platform-universal-nav')) return;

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

    // Hide role/tenant switcher unless DEMO_MODE=true
    if (!isDemo) {
      const roleSelectors = document.querySelectorAll('#tenantSelect, #tenant-select, #roleSelect, .tenant-select-group');
      roleSelectors.forEach(el => {
        el.style.display = 'none';
      });
    }

    // Nav CSS styles
    if (!document.getElementById('platform-universal-nav-styles')) {
      const styleEl = document.createElement('style');
      styleEl.id = 'platform-universal-nav-styles';
      styleEl.textContent = `
        #platform-universal-nav {
          position: sticky;
          top: 0;
          left: 0;
          width: 100%;
          min-height: 48px;
          background: #090e1a;
          border-bottom: 1px solid #1e293b;
          display: flex;
          align-items: center;
          justify-content: space-between;
          padding: 6px 18px;
          z-index: 999999;
          font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
          box-sizing: border-box;
          flex-wrap: wrap;
          gap: 10px;
        }
        #platform-universal-nav * {
          box-sizing: border-box;
          font-family: inherit;
        }
        .univ-nav-left {
          display: flex;
          align-items: center;
          gap: 14px;
          flex-wrap: wrap;
        }
        .univ-nav-brand {
          display: flex;
          align-items: center;
          gap: 8px;
          font-size: 13px;
          font-weight: 700;
          color: #f8fafc;
          text-decoration: none;
        }
        .univ-nav-brand-badge {
          background: linear-gradient(135deg, #2563eb, #7c3aed);
          padding: 2px 7px;
          border-radius: 5px;
          font-size: 10px;
          font-weight: 800;
          color: #fff;
          letter-spacing: 0.5px;
        }
        .univ-nav-links {
          display: flex;
          align-items: center;
          gap: 6px;
          flex-wrap: wrap;
        }
        .univ-nav-link {
          font-size: 12px;
          font-weight: 500;
          color: #94a3b8;
          text-decoration: none;
          padding: 5px 10px;
          border-radius: 6px;
          transition: all 0.15s;
          display: inline-flex;
          align-items: center;
          gap: 5px;
        }
        .univ-nav-link:hover {
          color: #fff;
          background: #1e293b;
        }
        .univ-nav-link.active {
          color: #fff;
          background: rgba(37, 99, 235, 0.25);
          border: 1px solid rgba(37, 99, 235, 0.4);
          font-weight: 600;
        }
        .univ-nav-right {
          display: flex;
          align-items: center;
          gap: 12px;
        }
        .univ-nav-org {
          display: flex;
          align-items: center;
          gap: 6px;
          font-size: 12px;
          color: #94a3b8;
          background: #111827;
          padding: 4px 10px;
          border-radius: 6px;
          border: 1px solid #1f293d;
        }
        .univ-nav-user {
          font-size: 12px;
          font-weight: 600;
          color: #f1f5f9;
          display: flex;
          align-items: center;
          gap: 6px;
        }
        .univ-role-badge {
          font-size: 10px;
          font-weight: 700;
          padding: 3px 8px;
          border-radius: 4px;
          text-transform: uppercase;
          letter-spacing: 0.4px;
        }
        .univ-role-platform_owner {
          background: rgba(139, 92, 246, 0.25);
          color: #c084fc;
          border: 1px solid rgba(139, 92, 246, 0.4);
        }
        .univ-role-org_admin {
          background: rgba(59, 130, 246, 0.25);
          color: #93c5fd;
          border: 1px solid rgba(59, 130, 246, 0.4);
        }
        .univ-role-supervisor {
          background: rgba(245, 158, 11, 0.25);
          color: #fcd34d;
          border: 1px solid rgba(245, 158, 11, 0.4);
        }
        .univ-role-agent {
          background: rgba(16, 185, 129, 0.25);
          color: #6ee7b7;
          border: 1px solid rgba(16, 185, 129, 0.4);
        }
        .univ-btn-logout {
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
        .univ-btn-logout:hover {
          background: rgba(239, 68, 68, 0.3);
          color: #fff;
        }
      `;
      document.head.appendChild(styleEl);
    }

    // Navbar DOM element
    const nav = document.createElement('div');
    nav.id = 'platform-universal-nav';

    const currentHash = (window.location.hash || '').replace('#', '');
    const linksHtml = items.map(item => {
      const parts = item.path.split('#');
      const itemUrl = parts[0];
      const itemHash = parts[1];

      let isActive = false;
      if (itemHash) {
        if (currentPath === itemUrl) {
          if (currentHash) {
            isActive = (currentHash === itemHash) || (currentHash === 'overview' && itemHash === 'dashboard') || (currentHash === 'health' && itemHash === 'system');
          } else {
            isActive = (itemHash === 'overview' || itemHash === 'dashboard');
          }
        }
      } else {
        isActive = (currentPath === itemUrl);
      }

      const icon = item.icon ? `<span>${item.icon}</span>` : '';
      return `<a href="${item.path}" class="univ-nav-link ${isActive ? 'active' : ''}">${icon}<span>${item.title}</span></a>`;
    }).join('');

    nav.innerHTML = `
      <div class="univ-nav-left">
        <a href="/login" class="univ-nav-brand">
          <span class="univ-nav-brand-badge">VOICE 2.0</span>
          <span>Contact Center</span>
        </a>
        <div class="univ-nav-links">
          ${linksHtml}
        </div>
      </div>
      <div class="univ-nav-right">
        <div class="univ-nav-org" title="Current Organisation">
          <span>🏢</span>
          <span style="font-weight:500;">${orgName}</span>
        </div>
        <div class="univ-nav-user" title="Signed in user">
          <span>👤</span>
          <span>${fullName}</span>
        </div>
        <span class="univ-role-badge univ-role-${role}">${roleLabel}</span>
        <button type="button" class="univ-btn-logout" onclick="window.platformLogout()" title="Sign out and return to login">
          <span>🚪</span>
          <span>Logout</span>
        </button>
      </div>
    `;

    document.body.prepend(nav);

    // Automatic supervisor view switch if role is supervisor
    if (role === 'supervisor') {
      setTimeout(() => {
        if (typeof window.switchView === 'function') {
          window.switchView('supervisor');
        }
      }, 250);
    }
  }

  window.platformLogout = function () {
    const loginUrl = sessionStorage.getItem('login_url') || '/login';
    sessionStorage.clear();
    window.location.replace(loginUrl);
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', injectNavbar);
  } else {
    injectNavbar();
  }
})();

