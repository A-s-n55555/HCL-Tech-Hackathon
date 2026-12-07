/*
 * Shared fetch helper. Owner: M1 (read-only for others).
 *   const data = await phApi.post('/api/ai/knowledge/ask/', {question: '...'});
 *   const cart = await phApi.get('/api/catalog/cart/');
 * Adds the CSRF token, sends and parses JSON, and throws a PhApiError carrying the
 * {"error": {"code", "message", "fields"}} shape for non-2xx responses.
 */
(function () {
  'use strict';

  function getCookie(name) {
    const parts = document.cookie ? document.cookie.split(';') : [];
    for (const part of parts) {
      const [key, ...rest] = part.trim().split('=');
      if (key === name) return decodeURIComponent(rest.join('='));
    }
    return null;
  }

  class PhApiError extends Error {
    constructor(status, error) {
      super((error && error.message) || 'Request failed. Please try again.');
      this.status = status;
      this.code = (error && error.code) || 'HTTP_' + status;
      this.fields = (error && error.fields) || {};
    }
  }

  async function request(method, url, body) {
    const headers = { 'Accept': 'application/json' };
    const options = { method, headers, credentials: 'same-origin' };
    if (method !== 'GET') {
      headers['X-CSRFToken'] = getCookie('csrftoken') || '';
      headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(body || {});
    }
    let response;
    try {
      response = await fetch(url, options);
    } catch (networkError) {
      throw new PhApiError(0, { code: 'NETWORK', message: 'Cannot reach ProcureHub. Check your connection.' });
    }
    let data = null;
    try { data = await response.json(); } catch (e) { data = null; }
    if (response.status === 401) {
      window.location.href = '/login/?next=' + encodeURIComponent(window.location.pathname);
    }
    if (!response.ok) throw new PhApiError(response.status, data && data.error);
    return data;
  }

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  /* Indian digit grouping: 1506000 -> "15,06,000" */
  function inr(value) {
    if (value === null || value === undefined || value === '') return '';
    const n = Number(value);
    const negative = n < 0;
    const [whole, frac] = Math.abs(n).toFixed(2).split('.');
    let out = whole;
    if (whole.length > 3) {
      const head = whole.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ',');
      out = head + ',' + whole.slice(-3);
    }
    if (frac !== '00') out += '.' + frac;
    return (negative ? '-' : '') + out;
  }

  window.PhApiError = PhApiError;
  window.phApi = {
    get: (url) => request('GET', url),
    post: (url, body) => request('POST', url, body),
    escapeHtml,
    inr,
  };
})();
