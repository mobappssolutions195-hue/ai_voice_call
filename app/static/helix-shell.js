/**
 * Helix Theme Helper — Dark/Light theme toggle & persistence (localStorage key: helix_theme).
 * Leaves the existing Antigravity sidebar/topbar in auth.js intact without rendering a duplicate sidebar.
 */
(function () {
  'use strict';

  const THEME_KEY = 'helix_theme';

  function getTheme() {
    const saved = localStorage.getItem(THEME_KEY);
    return saved === 'light' ? 'light' : 'dark';
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem(THEME_KEY, theme);
    document.querySelectorAll('[data-helix-theme-toggle]').forEach(btn => {
      btn.textContent = theme === 'dark' ? '☀️ Light mode' : '🌙 Dark mode';
      btn.setAttribute('aria-label', 'Toggle colour theme');
    });
  }

  function toggleTheme() {
    applyTheme(getTheme() === 'dark' ? 'light' : 'dark');
  }

  applyTheme(getTheme());
  window.HelixTheme = { getTheme, applyTheme, toggleTheme };
})();
