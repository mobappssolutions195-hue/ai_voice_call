/**
 * Enterprise AI Voice Platform - Shared Route Guard & RBAC Navigation
 * Enforces authenticated session, role route authorization, token header injection,
 * 401 handling, and dynamic left sidebar from /api/v1/me/navigation with minimalist topbar.
 */
(function () {
  'use strict';

  const ROLE_HOME = {
    platform_owner: '/platform-owner',
    org_admin: '/dashboard',
    supervisor: '/queues',
    agent: '/softphone'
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
      paths: ['/platform-owner', '/admin', '/admin-console', '/platform/organisations'],
      allowedRoles: ['platform_owner']
    },
    {
      paths: ['/dashboard'],
      allowedRoles: ['platform_owner', 'org_admin', 'supervisor']
    },
    {
      paths: ['/queues'],
      allowedRoles: ['platform_owner', 'org_admin', 'supervisor']
    },
    {
      paths: ['/softphone'],
      allowedRoles: ['platform_owner', 'org_admin', 'agent']
    },
    {
      paths: ['/tickets', '/customers'],
      allowedRoles: ['platform_owner', 'org_admin', 'supervisor', 'agent']
    },
    {
      paths: ['/calls', '/reports', '/analytics', '/reports/printable', '/demo/printable-report'],
      allowedRoles: ['platform_owner', 'org_admin', 'supervisor']
    },
    {
      paths: ['/whatsapp'],
      allowedRoles: ['platform_owner', 'org_admin', 'agent']
    },
    {
      paths: ['/chat', '/widget', '/templates', '/campaigns', '/knowledge', '/routing', '/ai-behaviour', '/team', '/audit'],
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

  // Do not guard public / login pages
  if (
    currentPath === '/' ||
    currentPath === '/app' ||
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
    // Allow new tabs (e.g. Printable View) opened from an authenticated tab to inherit session
    if (!sessionStorage.getItem('access_token')) {
      try {
        if (window.opener && !window.opener.closed && window.opener.sessionStorage) {
          const opToken = window.opener.sessionStorage.getItem('access_token');
          const opUser = window.opener.sessionStorage.getItem('user');
          if (opToken && opUser) {
            ['access_token', 'token', 'user', 'login_url', 'user_role', 'user_name', 'user_org', 'user_org_id'].forEach(k => {
              const v = window.opener.sessionStorage.getItem(k);
              if (v !== null) sessionStorage.setItem(k, v);
            });
          }
        }
      } catch (_) {}
    }
    if (!sessionStorage.getItem('access_token') && currentPath === '/reports/printable') {
      try {
        const raw = localStorage.getItem('_helix_print_handoff');
        if (raw) {
          localStorage.removeItem('_helix_print_handoff');
          const p = JSON.parse(raw);
          if (p && p.access_token && p.user && (!p.ts || (Date.now() - p.ts) < 30000)) {
            sessionStorage.setItem('access_token', p.access_token);
            sessionStorage.setItem('token', p.token || p.access_token);
            sessionStorage.setItem('user', p.user);
            if (p.login_url) sessionStorage.setItem('login_url', p.login_url);
          }
        }
      } catch (_) {}
    }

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

    const groups = (navData && navData.groups) || [];
    const isOwner = role === 'platform_owner';
    const switchHref = isDemo ? '/app' : '/login';
    const switchLabel = isDemo ? 'Switch workspace' : 'Switch account';

    // Navigation Styles (Single Sidebar + Minimal Topbar)
    if (!document.getElementById('platform-nav-styles')) {
      const styleEl = document.createElement('style');
      styleEl.id = 'platform-nav-styles';
      styleEl.textContent = `
        :root {
          --platform-sidebar-width: 244px;
          --platform-topbar-height: 54px;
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
          background: ${isOwner ? '#090e1a' : 'var(--header-bg, rgba(12, 14, 19, 0.85))'};
          backdrop-filter: blur(24px);
          border-bottom: 1px solid ${isOwner ? '#1e293b' : 'var(--border, hsl(222, 16%, 18%))'};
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
          border: 1px solid ${isOwner ? 'transparent' : 'var(--border, hsl(222, 16%, 18%))'};
          color: ${isOwner ? '#94a3b8' : 'var(--foreground, #f7f5f3)'};
          font-size: 18px;
          cursor: pointer;
          padding: 5px 9px;
          border-radius: 8px;
        }
        .topbar-mobile-toggle:hover {
          background: ${isOwner ? '#1e293b' : 'var(--card-elevated, hsl(224, 20%, 12%))'};
        }

        .topbar-brand-mobile {
          display: none;
          font-size: 13px;
          font-weight: 700;
          color: ${isOwner ? '#fff' : 'var(--foreground, #f7f5f3)'};
        }

        .topbar-right-actions {
          display: flex;
          align-items: center;
          gap: 10px;
          margin-left: auto;
        }

        .topbar-org-pill {
          display: flex;
          align-items: center;
          gap: 6px;
          font-size: 12px;
          color: ${isOwner ? '#94a3b8' : 'var(--muted-foreground, #9aa0ac)'};
          background: ${isOwner ? '#111827' : 'var(--card, hsl(224, 22%, 9%))'};
          padding: 5px 10px;
          border-radius: 999px;
          border: 1px solid ${isOwner ? '#1f293d' : 'var(--border, hsl(222, 16%, 18%))'};
          max-width: 200px;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
        }

        .topbar-user-pill {
          font-size: 12px;
          font-weight: 600;
          color: ${isOwner ? '#f1f5f9' : 'var(--foreground, #f7f5f3)'};
          display: flex;
          align-items: center;
          gap: 6px;
        }

        .topbar-role-badge {
          font-size: 10px;
          font-weight: 700;
          padding: 3px 8px;
          border-radius: 999px;
          text-transform: uppercase;
          letter-spacing: 0.4px;
        }
        .topbar-role-platform_owner {
          background: rgba(139, 92, 246, 0.25);
          color: #c084fc;
          border: 1px solid rgba(139, 92, 246, 0.4);
        }
        .topbar-role-org_admin {
          background: var(--primary-soft, rgba(37, 193, 146, 0.14));
          color: var(--primary, #25c192);
          border: 1px solid var(--primary, #25c192);
        }
        .topbar-role-supervisor {
          background: var(--status-warning-bg, rgba(245, 158, 11, 0.16));
          color: var(--status-warning, #fbbf24);
          border: 1px solid transparent;
        }
        .topbar-role-agent {
          background: var(--status-info-bg, rgba(59, 130, 246, 0.16));
          color: var(--status-info, #60a5fa);
          border: 1px solid transparent;
        }

        .topbar-btn-theme {
          background: transparent;
          border: 1px solid var(--border, hsl(222, 16%, 18%));
          color: var(--muted-foreground, #9aa0ac);
          font-size: 12px;
          font-weight: 500;
          padding: 5px 10px;
          border-radius: 8px;
          cursor: pointer;
        }
        .topbar-btn-theme:hover {
          color: var(--foreground, #f7f5f3);
          background: var(--card-elevated, hsl(224, 20%, 12%));
        }

        .topbar-btn-logout {
          background: rgba(239, 68, 68, 0.15);
          border: 1px solid rgba(239, 68, 68, 0.35);
          color: ${isOwner ? '#fca5a5' : 'var(--status-danger, #f87171)'};
          font-size: 11px;
          font-weight: 600;
          padding: 5px 10px;
          border-radius: 8px;
          cursor: pointer;
          display: flex;
          align-items: center;
          gap: 4px;
          transition: all 0.15s;
        }
        .topbar-btn-logout:hover {
          background: rgba(239, 68, 68, 0.25);
        }

        /* Left Fixed Sidebar */
        #platform-sidebar {
          position: fixed;
          top: 0;
          left: 0;
          bottom: 0;
          width: var(--platform-sidebar-width);
          background: ${isOwner ? '#0b1120' : 'var(--card, hsl(224, 22%, 9%))'};
          border-right: 1px solid ${isOwner ? '#1e293b' : 'var(--border, hsl(222, 16%, 18%))'};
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
          justify-content: space-between;
          gap: 10px;
          padding: 0 16px;
          border-bottom: 1px solid ${isOwner ? '#1e293b' : 'var(--border, hsl(222, 16%, 18%))'};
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
          font-size: 14px;
          font-weight: 700;
          color: ${isOwner ? '#f8fafc' : 'var(--foreground, #f7f5f3)'};
          display: flex;
          align-items: center;
          gap: 8px;
        }

        .helix-dot {
          width: 9px;
          height: 9px;
          border-radius: 999px;
          background: var(--primary, #25c192);
          display: inline-block;
        }

        .sidebar-nav-list {
          flex: 1;
          overflow-y: auto;
          padding: 12px 10px;
          display: flex;
          flex-direction: column;
          gap: 2px;
          scrollbar-width: thin;
          scrollbar-color: var(--border, #272b35) transparent;
        }
        .sidebar-nav-list::-webkit-scrollbar { width: 6px; }
        .sidebar-nav-list::-webkit-scrollbar-track { background: transparent; }
        .sidebar-nav-list::-webkit-scrollbar-thumb { background: var(--border, #272b35); border-radius: 999px; }

        .sidebar-group-label {
          font-size: 10px;
          font-weight: 600;
          letter-spacing: 0.08em;
          text-transform: uppercase;
          color: var(--muted-foreground, #9aa0ac);
          padding: 10px 10px 4px;
        }

        .sidebar-nav-item {
          display: flex;
          align-items: center;
          gap: 10px;
          padding: 8px 11px;
          border-radius: 10px;
          color: ${isOwner ? '#94a3b8' : 'var(--muted-foreground, #9aa0ac)'};
          text-decoration: none;
          font-size: 13px;
          font-weight: 500;
          transition: all 0.15s ease;
        }

        .sidebar-nav-item:hover {
          color: ${isOwner ? '#fff' : 'var(--foreground, #f7f5f3)'};
          background: ${isOwner ? '#1e293b' : 'var(--card-elevated, hsl(224, 20%, 12%))'};
        }

        .sidebar-nav-item.active {
          color: ${isOwner ? '#fff' : 'var(--foreground, #f7f5f3)'};
          background: ${isOwner ? 'rgba(37, 99, 235, 0.2)' : 'var(--card-elevated, hsl(224, 20%, 12%))'};
          border: 1px solid ${isOwner ? 'rgba(37, 99, 235, 0.4)' : 'transparent'};
          font-weight: 600;
        }

        .sidebar-nav-item.active .sidebar-nav-icon {
          color: ${isOwner ? '#fff' : 'var(--primary, #25c192)'};
        }

        .sidebar-nav-icon {
          font-size: 15px;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          width: 18px;
          height: 18px;
          flex-shrink: 0;
        }

        .sidebar-footer {
          padding: 10px;
          border-top: 1px solid var(--border, hsl(222, 16%, 18%));
          display: flex;
          flex-direction: column;
          gap: 6px;
        }

        .sidebar-switch-link {
          display: flex;
          align-items: center;
          gap: 8px;
          padding: 8px 10px;
          border-radius: 8px;
          border: 1px solid var(--border, hsl(222, 16%, 18%));
          color: var(--foreground, #f7f5f3);
          text-decoration: none;
          font-size: 12px;
          font-weight: 500;
        }
        .sidebar-switch-link:hover { background: var(--card-elevated, hsl(224, 20%, 12%)); }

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

    const SVG_ICONS = {
      dashboard: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/></svg>',
      reports: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3v18h18"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/></svg>',
      queues: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="2"/><path d="M16.24 7.76a6 6 0 0 1 0 8.49m-8.48-.01a6 6 0 0 1 0-8.49m11.31-2.82a10 10 0 0 1 0 14.14m-14.14 0a10 10 0 0 1 0-14.14"/></svg>',
      tickets: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="4"/><line x1="4.93" y1="4.93" x2="9.17" y2="9.17"/><line x1="14.83" y1="14.83" x2="19.07" y2="19.07"/><line x1="14.83" y1="9.17" x2="19.07" y2="4.93"/><line x1="4.93" y1="19.07" x2="9.17" y2="14.83"/></svg>',
      customers: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
      calls: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/></svg>',
      chat: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>',
      widget: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>',
      whatsapp: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14 9a2 2 0 0 1-2 2H6l-4 4V4c0-1.1.9-2 2-2h8a2 2 0 0 1 2 2v5Z"/><path d="M18 9h2a2 2 0 0 1 2 2v11l-4-4h-6a2 2 0 0 1-2-2v-1"/></svg>',
      templates: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>',
      campaigns: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>',
      knowledge: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/></svg>',
      routing: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="6" cy="6" r="3"/><circle cx="18" cy="18" r="3"/><path d="M6 9v6a3 3 0 0 0 3 3h6"/><circle cx="18" cy="6" r="3"/><path d="M18 9v6"/></svg>',
      ai: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="10" rx="2"/><circle cx="12" cy="5" r="2"/><path d="M12 7v4"/><line x1="8" y1="16" x2="8" y2="16"/><line x1="16" y1="16" x2="16" y2="16"/></svg>',
      team: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>',
      audit: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M9 15l2 2 4-4"/></svg>',
      softphone: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 18v-6a9 9 0 0 1 18 0v6"/><path d="M21 19a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3zM3 19a2 2 0 0 0 2 2h1a2 2 0 0 0 2-2v-3a2 2 0 0 0-2-2H3z"/></svg>'
    };

    const currentHash = (window.location.hash || '').replace('#', '');
    function renderNavLink(item) {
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
        isActive = (currentPath === itemUrl) || (itemUrl === '/tickets' && currentPath.startsWith('/tickets/'));
      }

      const rawIcon = SVG_ICONS[item.icon] || item.icon || '📄';
      const icon = `<span class="sidebar-nav-icon">${rawIcon}</span>`;
      return `
        <a href="${item.path}" class="sidebar-nav-item ${isActive ? 'active' : ''}" data-path="${item.path}">
          ${icon}
          <span>${item.title}</span>
        </a>
      `;
    }

    let navItemsHtml = '';
    if (!isOwner && groups.length > 0) {
      navItemsHtml = groups.map(g =>
        `<div class="sidebar-group-label">${g.label}</div>` + (g.items || []).map(renderNavLink).join('')
      ).join('');
    } else {
      navItemsHtml = items.map(renderNavLink).join('');
    }

    const sidebarHeaderHtml = isOwner
      ? `<span class="sidebar-brand-badge">VOICE 2.0</span><span class="sidebar-brand-text">Contact Center</span>`
      : `<span class="sidebar-brand-text"><span class="helix-dot"></span>Helix</span><span style="font-size:11px;color:var(--muted-foreground,#9aa0ac);max-width:110px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${orgName}</span>`;

    const sidebarFooterHtml = isOwner ? '' : `
      <div class="sidebar-footer">
        <a class="sidebar-switch-link" href="${switchHref}">⇄ ${switchLabel}</a>
      </div>
    `;

    sidebar.innerHTML = `
      <div class="sidebar-header">
        ${sidebarHeaderHtml}
      </div>
      <nav class="sidebar-nav-list" id="platform-sidebar-nav">
        ${navItemsHtml}
      </nav>
      ${sidebarFooterHtml}
    `;

    // Overlay for mobile
    const overlay = document.createElement('div');
    overlay.className = 'sidebar-overlay';
    overlay.id = 'platform-sidebar-overlay';
    overlay.onclick = () => {
      sidebar.classList.remove('open');
      overlay.classList.remove('open');
    };

    const curTheme = (window.HelixTheme && window.HelixTheme.getTheme()) ||
      (localStorage.getItem('helix_theme') === 'light' ? 'light' : 'dark');
    if (!isOwner) {
      document.documentElement.setAttribute('data-theme', curTheme);
      if (!document.querySelector('link[href*="helix-theme.css"]')) {
        const themeLink = document.createElement('link');
        themeLink.rel = 'stylesheet';
        themeLink.href = '/static/helix-theme.css';
        document.head.appendChild(themeLink);
      }
    }
    const themeLabel = curTheme === 'dark' ? '☀️ Light mode' : '🌙 Dark mode';
    const themeBtnHtml = isOwner
      ? ''
      : `<button type="button" class="topbar-btn-theme" data-helix-theme-toggle aria-label="Toggle colour theme" onclick="if(window.HelixTheme){window.HelixTheme.toggleTheme();}else{const next=document.documentElement.getAttribute('data-theme')==='light'?'dark':'light';document.documentElement.setAttribute('data-theme',next);localStorage.setItem('helix_theme',next);this.textContent=next==='dark'?'☀️ Light mode':'🌙 Dark mode';}">${themeLabel}</button>`;

    // Build Topbar DOM
    const topbar = document.createElement('header');
    topbar.id = 'platform-topbar';
    topbar.innerHTML = `
      <div style="display:flex; align-items:center; gap:10px;">
        <button type="button" class="topbar-mobile-toggle" id="sidebar-toggle-btn" aria-label="Toggle navigation">
          ☰
        </button>
        <span class="topbar-brand-mobile">${isOwner ? 'Voice 2.0' : 'Helix'}</span>
      </div>
      <div class="topbar-right-actions">
        ${themeBtnHtml}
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
          <span>Sign out</span>
        </button>
      </div>
    `;

    document.body.prepend(overlay);
    document.body.prepend(sidebar);
    document.body.prepend(topbar);
    if (window.HelixTheme) {
      window.HelixTheme.applyTheme(window.HelixTheme.getTheme());
    }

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
