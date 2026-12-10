/**
 * EquityLens AI V2 — Master Frontend Application Controller
 * Connects all 6 Google Stitch Apple Dark Liquid Glassmorphism screens,
 * Interactive Plotly Charts, Browser Local Storage, and Groq 'Alpha' (α) Copilot
 * to the Python FastAPI Backend.
 */

window.App = (function () {
  const API_BASE = (window.EQUITYLENS_CONFIG && window.EQUITYLENS_CONFIG.API_BASE_URL) || '';

  const STORAGE_KEYS = {
    PREFS: 'equitylens_prefs_v2',
    WATCHLIST: 'equitylens_watchlist_v2',
    PORTFOLIO: 'equitylens_portfolio_v2',
    NOTEBOOK: 'equitylens_notebook_v2',
  };

  const state = {
    currentView: 'home',
    directory: [],
    prefs: loadJson(STORAGE_KEYS.PREFS, { chartStyle: 'candle' }),
    watchlist: loadJson(STORAGE_KEYS.WATCHLIST, []),
    watchlistQuotes: [],

    // Homepage
    marketPulse: null,
    moversTab: 'gainers',
    niftyTf: '1y',

    // Company Terminal
    activeSymbol: null,
    companyBundle: null,
    companyTf: '1y',
    companyChartMode: 'candle',
    companySubtab: 'overview',
    financialBasis: 'Consolidated',

    // Compare Companies
    compareLoaded: false,
    compareData: null,
    cmpSymbolA: '',
    cmpSymbolB: '',
    cmpTf: '1y',
    cmpChartMode: 'candle',

    // Portfolio Tracker
    portfolioHoldings: loadJson(STORAGE_KEYS.PORTFOLIO, [
      { ticker: '', quantity: '', buy_price: '', buy_date: '' },
    ]),
    portfolioAnalysis: null,
    portTf: '1y',

    // Investor Notebook
    notes: loadJson(STORAGE_KEYS.NOTEBOOK, null),
    activeNoteId: null,
    activeTagFilter: 'ALL',

    // Alpha Copilot
    alphaHistory: [],
    alphaBusy: false,
    alphaJustClosedUntil: 0,

    // Live Market-Hours Engine
    marketOpen: false,
    liveTimer: null,
    tapeBuilt: false,
    lastPrices: {},
  };

  function isIstMarketOpenClient() {
    // Compute IST (UTC + 5:30) directly on client so initial chart defaults to 1D live intraday during NSE hours
    const nowUtcMs = Date.now();
    const istDate = new Date(nowUtcMs + 5.5 * 3600 * 1000);
    const day = istDate.getUTCDay(); // 0=Sun, 6=Sat
    if (day === 0 || day === 6) return false;
    const mins = istDate.getUTCHours() * 60 + istDate.getUTCMinutes();
    return mins >= 9 * 60 + 15 && mins <= 15 * 60 + 30;
  }

  const initialTf = isIstMarketOpenClient() ? '1d' : '1y';
  state.marketOpen = isIstMarketOpenClient();
  state.niftyTf = initialTf;
  state.companyTf = initialTf;
  state.cmpTf = initialTf;
  state.companyChartMode = state.prefs.chartStyle || 'candle';
  state.cmpChartMode = state.prefs.chartStyle || 'candle';

  // Migrate away from legacy pre-filled 3-stock starter rows if present in browser localStorage
  if (
    Array.isArray(state.portfolioHoldings) &&
    state.portfolioHoldings.length === 3 &&
    state.portfolioHoldings[0] &&
    Number(state.portfolioHoldings[0].quantity) === 250 &&
    Number(state.portfolioHoldings[0].buy_price) === 1210
  ) {
    state.portfolioHoldings = [{ ticker: '', quantity: '', buy_price: '', buy_date: '' }];
    saveJson(STORAGE_KEYS.PORTFOLIO, state.portfolioHoldings);
  }

  // ---------------------------------------------------------
  // Utilities & Formatting
  // ---------------------------------------------------------
  function loadJson(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (_) {
      return fallback;
    }
  }

  function saveJson(key, val) {
    try {
      localStorage.setItem(key, JSON.stringify(val));
    } catch (_) {}
  }

  function esc(str) {
    if (str === null || str === undefined) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function fmtInr(val, decimals = 2) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
    return '₹' + Number(val).toLocaleString('en-IN', {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    });
  }

  function fmtNum(val, decimals = 2, suffix = '') {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
    return Number(val).toLocaleString('en-IN', {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    }) + suffix;
  }

  /**
   * Strict Institutional Color Rule:
   * Any positive signed metric/ratio (> 0) -> Apple Green ('text-success')
   * Any negative signed metric/ratio (< 0) -> Apple Red ('text-error')
   * Zero or N/A -> neutral fallback
   */
  function signedCls(val, neutral = 'text-on-surface') {
    if (val === null || val === undefined || val === '' || Number.isNaN(Number(val))) return neutral;
    const n = Number(val);
    if (n > 0) return 'text-success';
    if (n < 0) return 'text-error';
    return neutral;
  }

  async function apiFetch(path, options = {}) {
    const res = await fetch(`${API_BASE}${path}`, options);
    if (!res.ok) {
      let msg = `HTTP ${res.status}`;
      try {
        const errJson = await res.json();
        if (errJson && errJson.detail) msg = errJson.detail;
      } catch (_) {}
      throw new Error(msg);
    }
    return res.json();
  }

  function thinkingDotsHtml(label = 'Loading') {
    return `
      <div class="inline-flex items-center gap-2 text-on-surface-variant text-body-md">
        <span>${esc(label)}</span>
        <span class="inline-flex items-center gap-1">
          <span class="w-1.5 h-1.5 rounded-full bg-primary alpha-dot-1"></span>
          <span class="w-1.5 h-1.5 rounded-full bg-secondary alpha-dot-2"></span>
          <span class="w-1.5 h-1.5 rounded-full bg-primary alpha-dot-3"></span>
        </span>
      </div>`;
  }

  // ---------------------------------------------------------
  // 1. Top Continuous 60fps Ticker Tape (Never pauses on hover)
  // ---------------------------------------------------------
  async function loadTickerTape() {
    try {
      const data = await apiFetch('/api/ticker-tape');
      const items = data.items || [];
      if (typeof data.market_open === 'boolean') {
        state.marketOpen = data.market_open;
        updateLiveBadges();
      }
      if (!items.length) return;

      const track = document.getElementById('tickerTrack');
      if (!track) return;

      // Update prices in-place after initial render so the 60fps scroll animation NEVER resets
      if (state.tapeBuilt && track.querySelector('[data-tape-price]')) {
        items.forEach(it => {
          const safeLbl = CSS && CSS.escape ? CSS.escape(it.label) : it.label;
          const colorCls = it.is_up ? 'text-success' : 'text-error';
          const arrow = it.is_up ? '▲' : '▼';
          const sign = it.change_pct >= 0 ? '+' : '';
          track.querySelectorAll(`[data-tape-price="${safeLbl}"]`).forEach(el => {
            el.textContent = it.formatted_price;
          });
          track.querySelectorAll(`[data-tape-chg="${safeLbl}"]`).forEach(el => {
            el.className = `font-mono ${colorCls}`;
            el.textContent = `${arrow} ${sign}${Number(it.change_pct).toFixed(2)}%`;
          });
        });
        return;
      }

      const buildPass = () =>
        items
          .map(it => {
            const colorCls = it.is_up ? 'text-success' : 'text-error';
            const arrow = it.is_up ? '▲' : '▼';
            const sign = it.change_pct >= 0 ? '+' : '';
            const clickable = !String(it.symbol || '').startsWith('^');
            const tagOpen = clickable
              ? `<button type="button" onclick="App.openCompany('${esc(it.symbol)}')" class="inline-flex items-center gap-2 hover:bg-white/[0.06] px-2 py-0.5 rounded-full transition-colors cursor-pointer">`
              : `<span class="inline-flex items-center gap-2 px-2 py-0.5">`;
            const tagClose = clickable ? `</button>` : `</span>`;
            return `${tagOpen}
              <span class="font-semibold text-on-surface tracking-wide">${esc(it.label)}</span>
              <span data-tape-price="${esc(it.label)}" class="font-mono text-on-surface-variant">${esc(it.formatted_price)}</span>
              <span data-tape-chg="${esc(it.label)}" class="font-mono ${colorCls}">${arrow} ${sign}${Number(it.change_pct).toFixed(2)}%</span>
            ${tagClose}`;
          })
          .join('<span class="text-white/[0.14] select-none">•</span>');

      const singlePass = `<div class="flex items-center gap-4 px-4 text-label-sm tabular-nums whitespace-nowrap">${buildPass()}</div>`;
      track.innerHTML = singlePass + singlePass;
      state.tapeBuilt = true;
    } catch (err) {
      console.warn('Ticker tape fetch warning:', err.message);
    }
  }

  function updateLiveBadges(timeLabel) {
    ['homeLiveBadge', 'companyLiveBadge'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.classList.toggle('hidden', !state.marketOpen);
    });
    if (timeLabel) {
      ['homeLiveTime', 'companyLiveTime'].forEach(id => {
        const tEl = document.getElementById(id);
        if (tEl) tEl.textContent = `• ${timeLabel}`;
      });
    }
  }

  function syncTimeframePills() {
    document.querySelectorAll('.nifty-tf').forEach(b => {
      const act = b.getAttribute('data-tf') === state.niftyTf;
      b.classList.toggle('bg-white/[0.14]', act);
      b.classList.toggle('text-on-surface', act);
      b.classList.toggle('text-on-surface-variant', !act);
    });
    document.querySelectorAll('.company-tf').forEach(b => {
      const act = b.getAttribute('data-ctf') === state.companyTf;
      b.classList.toggle('bg-white/[0.14]', act);
      b.classList.toggle('text-on-surface', act);
      b.classList.toggle('text-on-surface-variant', !act);
    });
    document.querySelectorAll('.cmp-tf').forEach(b => {
      const act = b.getAttribute('data-cmptf') === state.cmpTf;
      b.classList.toggle('bg-white/[0.14]', act);
      b.classList.toggle('text-on-surface', act);
      b.classList.toggle('text-on-surface-variant', !act);
    });
  }

  function flashPriceElement(el, newPrice, key) {
    if (!el || newPrice == null) return;
    const prev = state.lastPrices[key];
    state.lastPrices[key] = Number(newPrice);
    if (prev !== undefined && Number(newPrice) !== prev) {
      const cls = Number(newPrice) > prev ? 'flash-up' : 'flash-down';
      el.classList.remove('flash-up', 'flash-down');
      void el.offsetWidth;
      el.classList.add(cls);
    }
  }

  async function pollLiveMarketTick() {
    if (document.hidden) return;

    try {
      if (state.currentView === 'home' && state.marketPulse) {
        const tick = await apiFetch('/api/live-tick/%5ENSEI');
        state.marketOpen = Boolean(tick.market_open);
        updateLiveBadges(tick.checked_time_ist || tick.exchange_time_ist);
        const priceEl = document.getElementById('homeNiftyPrice');
        const deltaEl = document.getElementById('homeNiftyDelta');
        if (priceEl && tick.price != null) {
          priceEl.textContent = fmtNum(tick.price, 2);
          flashPriceElement(priceEl, tick.price, 'HOME_NIFTY');
        }
        if (deltaEl) {
          const isUp = (tick.change_pct || 0) >= 0;
          const sign = isUp ? '+' : '';
          deltaEl.textContent = `${sign}${fmtNum(tick.change || 0, 2)} (${sign}${Number(tick.change_pct || 0).toFixed(2)}%)`;
          deltaEl.className = `font-label text-label-sm ${isUp ? 'text-success' : 'text-error'}`;
          if (state.marketPulse.nifty && state.marketPulse.nifty.history) {
            Charts.applyLiveTick(state.marketPulse.nifty.history, tick, state.niftyTf);
            Charts.renderNiftyArea('homeNiftyChart', state.marketPulse.nifty.history, isUp);
          }
        }
      } else if (state.currentView === 'company' && state.companyBundle && state.activeSymbol) {
        const tick = await apiFetch(`/api/live-tick/${encodeURIComponent(state.activeSymbol)}`);
        state.marketOpen = Boolean(tick.market_open);
        updateLiveBadges(tick.checked_time_ist || tick.exchange_time_ist);
        const priceEl = document.getElementById('companyPrice');
        const chgEl = document.getElementById('companyChange');
        if (priceEl && tick.price != null) {
          priceEl.textContent = fmtInr(tick.price, 2);
          flashPriceElement(priceEl, tick.price, state.activeSymbol);
          state.companyBundle.price = tick.price;
        }
        if (chgEl) {
          const isUp = (tick.change_pct || 0) >= 0;
          const sign = isUp ? '+' : '';
          chgEl.textContent = `${sign}${fmtNum(tick.change || 0, 2)} (${sign}${Number(tick.change_pct || 0).toFixed(2)}%)`;
          chgEl.className = `font-label text-label-lg ${isUp ? 'text-success' : 'text-error'}`;
        }
        if (state.companySubtab === 'overview' && state.companyBundle.history && state.companyBundle.history.length) {
          Charts.applyLiveTick(state.companyBundle.history, tick, state.companyTf);
          Charts.renderStockPrice('companyMainPlotly', state.companyBundle.history, state.companyChartMode, state.companyBundle.code);
        }
      } else if (state.currentView === 'compare' && state.compareData && state.cmpSymbolA && state.cmpSymbolB) {
        const [tickA, tickB] = await Promise.all([
          apiFetch(`/api/live-tick/${encodeURIComponent(state.cmpSymbolA)}`),
          apiFetch(`/api/live-tick/${encodeURIComponent(state.cmpSymbolB)}`),
        ]);
        state.marketOpen = Boolean(tickA.market_open);
        updateLiveBadges(tickA.checked_time_ist || tickA.exchange_time_ist);
        const applyCmp = (sfx, compObj, tick) => {
          if (!compObj || !tick || tick.price == null) return;
          const pEl = document.getElementById(`cmpPrice${sfx}`);
          if (pEl) {
            pEl.textContent = fmtInr(tick.price, 2);
            flashPriceElement(pEl, tick.price, `CMP_${sfx}`);
          }
          if (compObj.history && compObj.history.length) {
            Charts.applyLiveTick(compObj.history, tick, state.cmpTf);
            Charts.renderStockPrice(`cmpChart${sfx}`, compObj.history, state.cmpChartMode, compObj.code);
          }
        };
        applyCmp('A', state.compareData.company_a, tickA);
        applyCmp('B', state.compareData.company_b, tickB);
      } else if (state.currentView === 'watchlist' && state.watchlist.length) {
        await renderWatchlist();
      }
    } catch (_) {}

    scheduleNextLivePoll();
  }

  function scheduleNextLivePoll() {
    clearTimeout(state.liveTimer);
    // 5-second real-time v8 ticks during NSE/BSE market hours (9:15 AM - 3:30 PM IST); 60s when closed
    const intervalMs = state.marketOpen ? 5000 : 60000;
    state.liveTimer = setTimeout(pollLiveMarketTick, intervalMs);
  }

  // ---------------------------------------------------------
  // 2. Navigation & Conditional Top Spotlight Search Bar
  // ---------------------------------------------------------
  function navigate(viewName) {
    state.currentView = viewName;

    document.querySelectorAll('.screen-view').forEach(el => {
      if (el.id === `view-${viewName}`) {
        el.classList.remove('hidden');
      } else {
        el.classList.add('hidden');
      }
    });

    // Conditional Top Search Bar: HIDDEN on Homepage, VISIBLE on Company & inner screens
    const topSearch = document.getElementById('topSearchForm');
    if (topSearch) {
      if (viewName === 'home') {
        topSearch.classList.add('hidden');
        topSearch.classList.remove('flex');
      } else {
        topSearch.classList.remove('hidden');
        topSearch.classList.add('flex');
      }
    }

    // Active Nav Pill Highlighting
    ['compare', 'watchlist', 'portfolio'].forEach(navKey => {
      const btn = document.getElementById(`nav-${navKey}`);
      if (!btn) return;
      if (navKey === viewName) {
        btn.classList.add('bg-white/[0.12]', 'text-on-surface');
        btn.classList.remove('text-on-surface-variant');
      } else {
        btn.classList.remove('bg-white/[0.12]', 'text-on-surface');
        btn.classList.add('text-on-surface-variant');
      }
    });

    // Close dropdowns
    const accMenu = document.getElementById('accountMenu');
    if (accMenu) accMenu.classList.add('hidden');
    hideAllSuggestions();

    // Screen-specific entry hooks
    if (viewName === 'compare' && !state.compareLoaded) {
      if (state.cmpSymbolA && state.cmpSymbolB) {
        runCompare();
      } else {
        comparePreset('MOVERS');
      }
    } else if (viewName === 'watchlist') {
      renderWatchlist();
    } else if (viewName === 'notebook') {
      renderNotesSidebar();
    }

    window.scrollTo({ top: 0, behavior: 'smooth' });
    setTimeout(() => window.dispatchEvent(new Event('resize')), 80);
  }

  // ---------------------------------------------------------
  // 3. Spotlight Search & Autocomplete (Hero + Top Navbar)
  // ---------------------------------------------------------
  function hideAllSuggestions() {
    ['heroSuggestions', 'topSuggestions', 'cmpSuggA', 'cmpSuggB', 'watchlistSuggestions'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.classList.add('hidden');
    });
  }

  function wireSearchBox(formId, inputId, suggId) {
    const form = document.getElementById(formId);
    const input = document.getElementById(inputId);
    const sugg = document.getElementById(suggId);
    if (!form || !input || !sugg) return;

    let timer = null;
    input.addEventListener('input', () => {
      clearTimeout(timer);
      const q = input.value.trim();
      if (!q) {
        sugg.classList.add('hidden');
        return;
      }
      timer = setTimeout(async () => {
        try {
          const data = await apiFetch(`/api/search?q=${encodeURIComponent(q)}&limit=7`);
          const results = data.results || [];
          if (!results.length) {
            sugg.classList.add('hidden');
            return;
          }
          sugg.innerHTML = results
            .map(
              r => `
              <button type="button" data-sym="${esc(r.symbol)}" class="sugg-item w-full px-4 py-2.5 flex items-center justify-between hover:bg-white/[0.08] transition-colors border-b border-white/[0.05] last:border-0 text-left">
                <div class="min-w-0 pr-3">
                  <p class="font-title text-body-md text-on-surface truncate">${esc(r.name)}</p>
                  <p class="font-label text-label-sm text-on-surface-variant">${esc(r.sector || 'NSE / BSE')}</p>
                </div>
                <span class="px-2.5 py-0.5 rounded-full bg-primary/15 border border-primary/30 font-mono text-label-sm text-primary shrink-0">${esc(r.code || r.symbol)}</span>
              </button>`
            )
            .join('');
          sugg.classList.remove('hidden');

          sugg.querySelectorAll('.sugg-item').forEach(btn => {
            btn.addEventListener('click', () => {
              const sym = btn.getAttribute('data-sym');
              input.value = '';
              sugg.classList.add('hidden');
              openCompany(sym);
            });
          });
        } catch (_) {}
      }, 180);
    });

    form.addEventListener('submit', async e => {
      e.preventDefault();
      const q = input.value.trim();
      if (!q) return;
      sugg.classList.add('hidden');
      try {
        const data = await apiFetch(`/api/search?q=${encodeURIComponent(q)}&limit=1`);
        const sym = data.results && data.results.length ? data.results[0].symbol : q.toUpperCase();
        input.value = '';
        openCompany(sym);
      } catch (_) {
        openCompany(q.toUpperCase());
      }
    });
  }

  // ---------------------------------------------------------
  // 4. Screen 1: Homepage Market Pulse
  // ---------------------------------------------------------
  async function loadMarketPulse() {
    try {
      const pulse = await apiFetch(`/api/market-pulse?period=${state.niftyTf}`);
      state.marketPulse = pulse;

      // Card 1: NIFTY 50
      const nf = pulse.nifty || {};
      const priceEl = document.getElementById('homeNiftyPrice');
      const deltaEl = document.getElementById('homeNiftyDelta');
      if (priceEl && nf.price) priceEl.textContent = fmtNum(nf.price, 2);
      if (deltaEl) {
        const isUp = (nf.change_pct || 0) >= 0;
        const sign = isUp ? '+' : '';
        deltaEl.textContent = `${sign}${fmtNum(nf.change || 0, 2)} (${sign}${Number(nf.change_pct || 0).toFixed(2)}%)`;
        deltaEl.className = `font-label text-label-sm ${isUp ? 'text-success' : 'text-error'}`;
        Charts.renderNiftyArea('homeNiftyChart', nf.history || [], isUp);
      }

      // Card 2: Movers + Sector Indicators
      renderTrendingPills();
      renderHomeMovers();
      const secGrid = document.getElementById('homeSectorsGrid');
      if (secGrid) {
        secGrid.innerHTML = (pulse.sectors || [])
          .map(s => {
            const cls = s.is_up ? 'text-success' : 'text-error';
            const sign = s.change_pct >= 0 ? '+' : '';
            return `
              <div class="rounded-md bg-white/[0.03] border border-white/[0.06] px-3 py-2 flex items-center justify-between">
                <span class="font-label text-label-sm text-on-surface-variant">${esc(s.name)}</span>
                <span class="font-mono text-label-sm ${cls}">${sign}${Number(s.change_pct).toFixed(2)}%</span>
              </div>`;
          })
          .join('');
      }

      // Card 3: Latest Market News
      const newsEl = document.getElementById('homeNewsList');
      if (newsEl) {
        const articles = pulse.news || [];
        newsEl.innerHTML = articles.length
          ? articles
              .map(
                n => `
              <a href="${esc(n.url)}" target="_blank" rel="noopener noreferrer" class="group rounded-lg bg-white/[0.03] hover:bg-white/[0.07] border border-white/[0.07] hover:border-primary/40 p-3 flex flex-col gap-1.5 transition-all">
                <div class="flex items-start justify-between gap-2">
                  <p class="font-body text-body-md text-on-surface group-hover:text-primary transition-colors line-clamp-2">${esc(n.title)}</p>
                  <span class="material-symbols-outlined text-[15px] text-on-surface-variant group-hover:text-primary shrink-0 mt-0.5">open_in_new</span>
                </div>
                <div class="flex items-center justify-between text-label-sm text-on-surface-variant">
                  <span class="font-medium text-on-surface/80">${esc(n.source)}</span>
                  <span>${esc(n.published)}</span>
                </div>
              </a>`
              )
              .join('')
          : '<p class="text-body-md text-on-surface-variant py-6 text-center">No recent market headlines available.</p>';
      }
    } catch (err) {
      console.error('Market pulse error:', err);
    }
  }

  function renderTrendingPills() {
    const wrap = document.getElementById('trendingPills');
    if (!wrap || !state.marketPulse) return;
    // Live: today's biggest NSE movers by absolute % change (no fixed company list)
    const movers = [...(state.marketPulse.gainers || []), ...(state.marketPulse.losers || [])]
      .filter(m => m && m.symbol)
      .sort((a, b) => Math.abs(b.change_pct || 0) - Math.abs(a.change_pct || 0))
      .slice(0, 5);
    if (!movers.length) {
      wrap.innerHTML = '<span class="text-label-sm text-on-surface-variant">—</span>';
      return;
    }
    wrap.innerHTML = movers
      .map(m => {
        const cls = signedCls(m.change_pct, 'text-on-surface-variant');
        const sign = m.change_pct > 0 ? '+' : '';
        return `<button type="button" onclick="App.openCompany('${esc(m.symbol)}')" class="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-white/[0.06] backdrop-blur-xl border border-white/[0.11] text-label-sm font-mono text-on-surface hover:bg-white/[0.12] hover:border-primary/50 transition-colors">${esc(m.code)} <span class="${cls}">${sign}${Number(m.change_pct).toFixed(2)}%</span></button>`;
      })
      .join('');
  }

  function renderHomeMovers() {
    if (!state.marketPulse) return;
    const list = state.moversTab === 'gainers' ? state.marketPulse.gainers || [] : state.marketPulse.losers || [];
    const wrap = document.getElementById('homeMoversList');
    if (!wrap) return;

    if (!list.length) {
      wrap.innerHTML = '<p class="text-body-md text-on-surface-variant py-4 text-center">No movers data in current session.</p>';
      return;
    }

    wrap.innerHTML = list
      .map(m => {
        const isUp = m.change_pct >= 0;
        const sign = isUp ? '+' : '';
        const pillCls = isUp
          ? 'bg-success/15 text-success border-success/30'
          : 'bg-error/15 text-error border-error/30';
        return `
          <button type="button" onclick="App.openCompany('${esc(m.symbol)}')" class="w-full rounded-lg bg-white/[0.03] hover:bg-white/[0.08] border border-white/[0.06] px-3.5 py-2.5 flex items-center justify-between transition-colors text-left cursor-pointer">
            <div class="min-w-0 pr-2">
              <p class="font-title text-body-md text-on-surface truncate">${esc(m.code)}</p>
              <p class="font-label text-label-sm text-on-surface-variant truncate">${esc(m.name)}</p>
            </div>
            <div class="flex items-center gap-2.5 tabular-nums shrink-0">
              <span class="font-mono text-body-md text-on-surface">${esc(m.formatted_price)}</span>
              <span class="px-2 py-0.5 rounded-full border font-mono text-label-sm ${pillCls}">${sign}${Number(m.change_pct).toFixed(2)}%</span>
            </div>
          </button>`;
      })
      .join('');
  }

  // ---------------------------------------------------------
  // 5. Screen 2: Company Research Terminal
  // ---------------------------------------------------------
  function buildSparklineSvg(series, isPositive = true) {
    const clean = (series || []).map(v => Number(v) || 0);
    if (clean.length < 2) return '';
    const min = Math.min(...clean);
    const max = Math.max(...clean);
    const span = max - min || 1;
    const w = 88;
    const h = 26;
    const pts = clean
      .map((val, idx) => {
        const x = (idx / (clean.length - 1)) * w;
        const y = h - 3 - ((val - min) / span) * (h - 6);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');
    const stroke = isPositive ? '#30D158' : '#0A84FF';
    return `
      <svg class="w-20 h-7 shrink-0" viewBox="0 0 ${w} ${h}" fill="none" aria-hidden="true">
        <polyline points="${pts}" stroke="${stroke}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"></polyline>
      </svg>`;
  }

  async function openCompany(symbol) {
    if (!symbol) return;
    navigate('company');
    setCompanySubtab('overview');

    const banner = document.getElementById('companyLoadingBanner');
    const bannerTxt = document.getElementById('companyLoadingText');
    const contentWrap = document.getElementById('companyContentWrap');
    if (banner) banner.classList.remove('hidden');
    if (contentWrap) contentWrap.classList.add('opacity-40', 'pointer-events-none');
    if (bannerTxt) {
      bannerTxt.textContent = `Extracting financial statements & market data for ${String(symbol).toUpperCase()}...`;
    }

    try {
      const bundle = await apiFetch(`/api/company/${encodeURIComponent(symbol)}?period=${state.companyTf}&include_ai=true`);
      state.activeSymbol = bundle.symbol;
      state.companyBundle = bundle;
      renderCompanyBundle(bundle);
    } catch (err) {
      if (bannerTxt) bannerTxt.textContent = `Could not load ${symbol}: ${err.message}`;
      if (contentWrap) contentWrap.classList.remove('opacity-40', 'pointer-events-none');
      return;
    }

    if (contentWrap) contentWrap.classList.remove('opacity-40', 'pointer-events-none');
    if (banner) banner.classList.add('hidden');
  }

  function renderCompanyBundle(b) {
    const k = b.hero_kpis || {};
    const isUp = (b.change_pct || 0) >= 0;
    const sign = isUp ? '+' : '';

    // Hero Header
    const badge = document.getElementById('companyBadge');
    if (badge) badge.textContent = (b.code || b.symbol || 'EQ').slice(0, 2).toUpperCase();

    const setTxt = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.textContent = val;
    };

    setTxt('companyName', b.name || b.symbol);
    setTxt('companyTicker', b.symbol);
    setTxt('companySector', `${b.sector || 'NSE'} • ${k.market_cap || 'Large Cap'}`);
    setTxt('companyPrice', fmtInr(b.price, 2));
    state.lastPrices[b.symbol] = Number(b.price);
    if (typeof b.market_open === 'boolean') state.marketOpen = b.market_open;
    updateLiveBadges(b.exchange_time_ist);

    const chgEl = document.getElementById('companyChange');
    if (chgEl) {
      chgEl.textContent = `${sign}${fmtNum(b.change || 0, 2)} (${sign}${Number(b.change_pct || 0).toFixed(2)}%)`;
      chgEl.className = `font-label text-label-lg ${isUp ? 'text-success' : 'text-error'}`;
    }

    setTxt(
      'companyMetaSub',
      `P/E: ${k.pe ? k.pe + 'x' : 'N/A'}  •  ROE: ${k.roe_pct != null ? k.roe_pct + '%' : 'N/A'}  •  EPS: ${k.eps != null ? '₹' + k.eps : 'N/A'}  •  Div Yield: ${k.div_yield_pct != null ? k.div_yield_pct + '%' : '0%'}`
    );
    setTxt(
      'chartRangeLabel',
      `52W Low / High: ${k.low_52w ? fmtInr(k.low_52w) : '—'} – ${k.high_52w ? fmtInr(k.high_52w) : '—'}`
    );

    syncWatchlistButton();

    // 1. 6 Sparkline KPI Cards
    const sparkGrid = document.getElementById('companySparklineGrid');
    if (sparkGrid) {
      const sparks = (b.financials && b.financials.sparkline_kpis) || [];
      sparkGrid.innerHTML = sparks
        .map(sp => {
          const yoy = sp.yoy_pct;
          const yoyStr =
            yoy !== null && yoy !== undefined ? `${yoy > 0 ? '+' : ''}${yoy}% YoY` : '5Y Trend';
          const yoyCls = yoy !== null && yoy !== undefined ? signedCls(yoy, 'text-on-surface-variant') : 'text-on-surface-variant';
          const isNegVal = String(sp.formatted || '').trim().startsWith('-');
          const valCls = isNegVal ? 'text-error' : 'text-on-surface';
          const sparkPositive = yoy !== null && yoy !== undefined ? Number(yoy) >= 0 : !isNegVal;
          return `
            <article class="rounded-xl bg-white/[0.045] backdrop-blur-2xl border border-white/[0.10] border-t-white/[0.16] p-4 flex flex-col justify-between gap-2.5 tabular-nums">
              <p class="font-label text-label-sm text-on-surface-variant">${esc(sp.label)}</p>
              <p class="font-headline text-title-lg ${valCls}">${esc(sp.formatted)}</p>
              <div class="flex items-center justify-between gap-2 pt-1">
                <span class="font-mono text-[11px] ${yoyCls}">${esc(yoyStr)}</span>
                ${buildSparklineSvg(sp.series, sparkPositive)}
              </div>
            </article>`;
        })
        .join('');
    }

    // 2. 5-Card AI Analyst Report
    renderCompanyAiCards(b.ai_report || {});

    // 3. Main Interactive Candlestick / Line + Volume Plotly Chart
    updateCompanyChartModeButtons();
    Charts.renderStockPrice('companyMainPlotly', b.history || [], state.companyChartMode, b.code);

    // 4. Screener-Style Institutional Financials
    renderCompanyFinancialTables(b.financials || {});

    // 5. Key Ratios Sub-Tab Current Labels (Positive -> Green, Negative -> Red)
    const setSignedRatio = (id, val, suffix) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.textContent = val != null ? `${val}${suffix}` : 'N/A';
      el.className = `font-headline text-title-lg tabular-nums ${val != null ? signedCls(val) : 'text-on-surface-variant'}`;
    };
    setSignedRatio('ratioCurPE', k.pe, 'x');
    setSignedRatio('ratioCurPB', k.pb, 'x');
    setSignedRatio('ratioCurROE', k.roe_pct, '%');
    setSignedRatio('ratioCurOPM', k.op_margin_pct, '%');

    // 6. Peers Table & News Sub-Tab
    renderPeersTable(b.peers || {});
    renderCompanyNews(b.news || []);
  }

  function renderCompanyAiCards(memo) {
    const grid = document.getElementById('companyAiCardsGrid');
    if (!grid) return;

    const cards = [
      { num: '1', title: 'Business Overview', accent: 'text-success bg-success/15 border-success/30', body: memo.business_overview },
      { num: '2', title: 'Financial Performance', accent: 'text-primary bg-primary/15 border-primary/30', body: memo.financial_performance },
      { num: '3', title: 'Valuation Analysis', accent: 'text-secondary bg-secondary/15 border-secondary/30', body: memo.valuation_analysis },
      { num: '4', title: 'Risks & Opportunities', accent: 'text-amber-400 bg-amber-400/15 border-amber-400/30', body: memo.risks_opportunities },
      {
        num: '5',
        title: 'Analyst Conclusion',
        accent: 'text-primary bg-primary/15 border-primary/30',
        body: memo.analyst_conclusion,
        verdict: memo.overall_view,
      },
    ];

    grid.innerHTML = cards
      .map(
        c => `
        <article class="rounded-xl bg-white/[0.045] backdrop-blur-2xl border border-white/[0.10] border-t-white/[0.16] p-4 flex flex-col justify-between gap-3">
          <div class="flex flex-col gap-2.5">
            <div class="flex items-center gap-2">
              <span class="w-5 h-5 rounded-md border ${c.accent} font-mono text-[11px] font-semibold flex items-center justify-center">${c.num}</span>
              <h3 class="font-title text-title-md text-on-surface">${esc(c.title)}</h3>
            </div>
            <p class="font-body text-body-md text-on-surface-variant leading-relaxed">${esc(c.body || 'Synthesizing fundamental data...')}</p>
          </div>
          ${
            c.verdict
              ? `<div class="rounded-lg bg-success/10 border border-success/30 p-3 mt-1">
                   <p class="font-label text-[10px] uppercase tracking-wider text-success font-semibold">Overall View</p>
                   <p class="font-body text-label-lg text-on-surface mt-0.5">${esc(c.verdict)}</p>
                 </div>`
              : ''
          }
        </article>`
      )
      .join('');
  }

  function buildFinancialTableHtml(title, subtitle, tableObj, extraFooterHtml = '') {
    const cols = (tableObj && tableObj.columns) || [];
    const rows = (tableObj && tableObj.rows) || [];

    if (!cols.length || !rows.length) {
      return `
        <div class="p-5">
          <h3 class="font-headline text-title-lg text-on-surface">${esc(title)}</h3>
          <p class="text-body-md text-on-surface-variant mt-2">Exchange statement rows not reported for this security.</p>
        </div>`;
    }

    const ths = cols.map(c => `<th class="py-3 px-4 text-right font-mono font-medium whitespace-nowrap">${esc(c)}</th>`).join('');
    const trs = rows
      .map(r => {
        const rowCls = r.highlight
          ? 'bg-white/[0.035] font-semibold text-on-surface'
          : 'text-on-surface-variant hover:bg-white/[0.025]';
        const labelHtml = esc(r.label).replace(/^ {2}• /, '<span class="pl-4 text-on-surface-variant">• </span>');
        const tds = (r.values || [])
          .map(v => {
            if (v === null || v === undefined) return '<td class="py-2.5 px-4 text-right font-mono text-on-surface-variant/50">—</td>';
            const suffix = r.is_pct ? '%' : '';
            const decimals = r.is_pct ? 1 : Number.isInteger(v) ? 0 : 2;
            const isSignedRatioRow = r.is_pct && !String(r.label || '').includes('Tax') && !String(r.label || '').includes('%');
            let cellColor = '';
            if (Number(v) < 0) {
              cellColor = 'text-error';
            } else if ((r.label === 'OPM %' || r.label === 'ROCE %' || r.label === 'CFO / EBITDA %' || isSignedRatioRow) && Number(v) > 0) {
              cellColor = 'text-success';
            }
            return `<td class="py-2.5 px-4 text-right font-mono whitespace-nowrap ${cellColor}">${fmtNum(v, decimals, suffix)}</td>`;
          })
          .join('');
        return `<tr class="border-b border-white/[0.05] last:border-0 transition-colors ${rowCls}">
          <td class="py-2.5 px-5 text-left whitespace-nowrap">${labelHtml}</td>
          ${tds}
        </tr>`;
      })
      .join('');

    return `
      <div class="px-5 py-4 border-b border-white/[0.08] flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 class="font-headline text-title-lg text-on-surface">${esc(title)}</h3>
          ${subtitle ? `<p class="font-label text-label-sm text-on-surface-variant mt-0.5">${esc(subtitle)}</p>` : ''}
        </div>
      </div>
      <div class="overflow-x-auto">
        <table class="w-full border-collapse tabular-nums text-body-md">
          <thead>
            <tr class="border-b border-white/[0.08] bg-white/[0.02] text-label-sm text-on-surface-variant">
              <th class="py-3 px-5 text-left font-medium">Particulars</th>
              ${ths}
            </tr>
          </thead>
          <tbody>${trs}</tbody>
        </table>
      </div>
      ${extraFooterHtml}`;
  }

  function renderCompanyFinancialTables(fin) {
    const basisLabel = 'Consolidated Figures in ₹ Crores';
    const noteEl = document.getElementById('financialBasisNote');
    if (noteEl) {
      noteEl.textContent = 'Consolidated Exchange Filings • Figures in ₹ Cr';
    }

    // 1. Quarterly Results
    const qWrap = document.getElementById('tableQuarterlyWrap');
    if (qWrap) {
      qWrap.innerHTML = buildFinancialTableHtml('Quarterly Results', basisLabel, fin.quarterly_results);
    }

    // 2. Annual P&L + 4 Compounded Growth Cards (Positive -> Green, Negative -> Red)
    const gc = fin.growth_cards || {};
    const fmtG = v => (v !== null && v !== undefined ? `${v > 0 ? '+' : ''}${v}%` : '—');
    const clsG = v => signedCls(v, 'text-on-surface-variant');
    const latestRoe = gc.roe_summary && gc.roe_summary.Latest;
    const growthHtml = `
      <div class="p-4 bg-white/[0.02] border-t border-white/[0.08] grid grid-cols-2 lg:grid-cols-4 gap-3 tabular-nums">
        <div class="rounded-lg bg-white/[0.03] border border-white/[0.07] p-3">
          <p class="font-title text-label-lg text-on-surface mb-1.5">Compounded Sales Growth</p>
          <div class="flex justify-between text-label-sm"><span class="text-on-surface-variant">5 Years:</span><span class="font-mono ${clsG(gc.sales_growth && gc.sales_growth['5Y'])}">${fmtG(gc.sales_growth && gc.sales_growth['5Y'])}</span></div>
          <div class="flex justify-between text-label-sm"><span class="text-on-surface-variant">3 Years:</span><span class="font-mono ${clsG(gc.sales_growth && gc.sales_growth['3Y'])}">${fmtG(gc.sales_growth && gc.sales_growth['3Y'])}</span></div>
          <div class="flex justify-between text-label-sm"><span class="text-on-surface-variant">TTM / 1Y:</span><span class="font-mono ${clsG(gc.sales_growth && gc.sales_growth['1Y'])}">${fmtG(gc.sales_growth && gc.sales_growth['1Y'])}</span></div>
        </div>
        <div class="rounded-lg bg-white/[0.03] border border-white/[0.07] p-3">
          <p class="font-title text-label-lg text-on-surface mb-1.5">Compounded Profit Growth</p>
          <div class="flex justify-between text-label-sm"><span class="text-on-surface-variant">5 Years:</span><span class="font-mono ${clsG(gc.profit_growth && gc.profit_growth['5Y'])}">${fmtG(gc.profit_growth && gc.profit_growth['5Y'])}</span></div>
          <div class="flex justify-between text-label-sm"><span class="text-on-surface-variant">3 Years:</span><span class="font-mono ${clsG(gc.profit_growth && gc.profit_growth['3Y'])}">${fmtG(gc.profit_growth && gc.profit_growth['3Y'])}</span></div>
          <div class="flex justify-between text-label-sm"><span class="text-on-surface-variant">TTM / 1Y:</span><span class="font-mono ${clsG(gc.profit_growth && gc.profit_growth['1Y'])}">${fmtG(gc.profit_growth && gc.profit_growth['1Y'])}</span></div>
        </div>
        <div class="rounded-lg bg-white/[0.03] border border-white/[0.07] p-3">
          <p class="font-title text-label-lg text-on-surface mb-1.5">Stock Price CAGR</p>
          <div class="flex justify-between text-label-sm"><span class="text-on-surface-variant">5 Years:</span><span class="font-mono ${clsG(gc.price_cagr && gc.price_cagr['5Y'])}">${fmtG(gc.price_cagr && gc.price_cagr['5Y'])}</span></div>
          <div class="flex justify-between text-label-sm"><span class="text-on-surface-variant">3 Years:</span><span class="font-mono ${clsG(gc.price_cagr && gc.price_cagr['3Y'])}">${fmtG(gc.price_cagr && gc.price_cagr['3Y'])}</span></div>
          <div class="flex justify-between text-label-sm"><span class="text-on-surface-variant">1 Year:</span><span class="font-mono ${clsG(gc.price_cagr && gc.price_cagr['1Y'])}">${fmtG(gc.price_cagr && gc.price_cagr['1Y'])}</span></div>
        </div>
        <div class="rounded-lg bg-white/[0.03] border border-white/[0.07] p-3 flex flex-col justify-between">
          <p class="font-title text-label-lg text-on-surface">Return on Equity</p>
          <div class="flex items-baseline justify-between mt-2">
            <span class="text-label-sm text-on-surface-variant">Latest ROE:</span>
            <span class="font-headline text-title-lg ${clsG(latestRoe)}">${latestRoe != null ? latestRoe + '%' : '—'}</span>
          </div>
        </div>
      </div>`;

    const pnlWrap = document.getElementById('tableAnnualPnlWrap');
    if (pnlWrap) {
      pnlWrap.innerHTML = buildFinancialTableHtml('Profit & Loss', basisLabel, fin.annual_pnl, growthHtml);
    }

    // 3. Balance Sheet
    const bsWrap = document.getElementById('tableBalanceSheetWrap');
    if (bsWrap) {
      bsWrap.innerHTML = buildFinancialTableHtml('Balance Sheet', basisLabel, fin.balance_sheet);
    }

    // 4. Cash Flows (NO +/- collapse icons, NO bracketed title)
    const cfWrap = document.getElementById('tableCashFlowsWrap');
    if (cfWrap) {
      cfWrap.innerHTML = buildFinancialTableHtml('Cash Flows', basisLabel, fin.cash_flows);
    }

    // 5. Working Capital & ROCE Ratios
    const ratWrap = document.getElementById('tableRatiosWrap');
    if (ratWrap) {
      ratWrap.innerHTML = buildFinancialTableHtml(
        'Ratios & Working Capital Cycle',
        'Efficiency days & Return on Capital Employed (ROCE %)',
        fin.working_capital_ratios
      );
    }

    // 6. Shareholding Pattern
    const shWrap = document.getElementById('tableShareholdingWrap');
    if (shWrap) {
      const sh = fin.shareholding_pattern || {};
      const shRows = (sh.rows || []).map(r => ({ ...r, is_pct: true }));
      shWrap.innerHTML = buildFinancialTableHtml(
        'Shareholding Pattern',
        `Numbers in percentages (%) • Source: ${sh.source || 'Exchange Filings'}`,
        { columns: sh.columns || [], rows: shRows }
      );
    }
  }

  function renderPeersTable(peersObj) {
    const wrap = document.getElementById('peersTableWrap');
    if (!wrap) return;
    const list = peersObj.peers || [];
    const med = peersObj.median || {};

    if (!list.length) {
      wrap.innerHTML = '<p class="p-5 text-body-md text-on-surface-variant">No sector peers found.</p>';
      return;
    }

    const trs = list
      .map(p => {
        const cls = p.is_target ? 'bg-primary/10 font-semibold text-on-surface' : 'hover:bg-white/[0.04] text-on-surface-variant';
        return `
          <tr class="border-b border-white/[0.06] transition-colors ${cls}">
            <td class="py-3 px-5">
              <button type="button" onclick="App.openCompany('${esc(p.symbol)}')" class="text-left font-title text-on-surface hover:text-primary transition-colors cursor-pointer">
                ${esc(p.name)} ${p.is_target ? '<span class="ml-1.5 px-2 py-0.5 rounded-full bg-primary/20 text-primary font-mono text-[10px]">Current</span>' : ''}
              </button>
            </td>
            <td class="py-3 px-4 text-right font-mono">${p.cmp != null ? fmtInr(p.cmp) : '—'}</td>
            <td class="py-3 px-4 text-right font-mono ${signedCls(p.pe)}">${p.pe != null ? p.pe + 'x' : '—'}</td>
            <td class="py-3 px-4 text-right font-mono">${esc(p.formatted_mcap || '—')}</td>
            <td class="py-3 px-4 text-right font-mono">${p.div_yield_pct != null ? p.div_yield_pct + '%' : '—'}</td>
            <td class="py-3 px-4 text-right font-mono ${signedCls(p.qtr_sales_var_pct)}">${p.qtr_sales_var_pct != null ? (p.qtr_sales_var_pct > 0 ? '+' : '') + p.qtr_sales_var_pct + '%' : '—'}</td>
            <td class="py-3 px-4 text-right font-mono ${signedCls(p.qtr_profit_var_pct)}">${p.qtr_profit_var_pct != null ? (p.qtr_profit_var_pct > 0 ? '+' : '') + p.qtr_profit_var_pct + '%' : '—'}</td>
            <td class="py-3 px-4 text-right font-mono ${signedCls(p.roe_pct)}">${p.roe_pct != null ? p.roe_pct + '%' : '—'}</td>
          </tr>`;
      })
      .join('');

    wrap.innerHTML = `
      <div class="px-5 py-4 border-b border-white/[0.08] flex items-center justify-between">
        <h3 class="font-headline text-title-lg text-on-surface">Sector Peer Comparison</h3>
        <span class="font-label text-label-sm text-on-surface-variant">Click any peer to open its terminal</span>
      </div>
      <table class="w-full text-left border-collapse tabular-nums text-body-md">
        <thead>
          <tr class="border-b border-white/[0.08] bg-white/[0.02] text-label-sm text-on-surface-variant">
            <th class="py-3 px-5">Company</th>
            <th class="py-3 px-4 text-right">CMP (₹)</th>
            <th class="py-3 px-4 text-right">P/E</th>
            <th class="py-3 px-4 text-right">Market Cap</th>
            <th class="py-3 px-4 text-right">Div Yld %</th>
            <th class="py-3 px-4 text-right">Qtr Sales Var</th>
            <th class="py-3 px-4 text-right">Qtr Profit Var</th>
            <th class="py-3 px-4 text-right">ROE %</th>
          </tr>
        </thead>
        <tbody>
          ${trs}
          <tr class="bg-white/[0.03] font-semibold text-on-surface">
            <td class="py-3 px-5">Median (${list.length} Peer Cos.)</td>
            <td class="py-3 px-4 text-right font-mono">${med.cmp != null ? fmtInr(med.cmp) : '—'}</td>
            <td class="py-3 px-4 text-right font-mono">${med.pe != null ? med.pe + 'x' : '—'}</td>
            <td class="py-3 px-4 text-right font-mono">${med.market_cap_cr != null ? '₹' + fmtNum(med.market_cap_cr, 0) + ' Cr' : '—'}</td>
            <td class="py-3 px-4 text-right font-mono">${med.div_yield_pct != null ? med.div_yield_pct + '%' : '—'}</td>
            <td class="py-3 px-4 text-right font-mono ${signedCls(med.qtr_sales_var_pct)}">${med.qtr_sales_var_pct != null ? (med.qtr_sales_var_pct > 0 ? '+' : '') + med.qtr_sales_var_pct + '%' : '—'}</td>
            <td class="py-3 px-4 text-right font-mono ${signedCls(med.qtr_profit_var_pct)}">${med.qtr_profit_var_pct != null ? (med.qtr_profit_var_pct > 0 ? '+' : '') + med.qtr_profit_var_pct + '%' : '—'}</td>
            <td class="py-3 px-4 text-right font-mono ${signedCls(med.roe_pct)}">${med.roe_pct != null ? med.roe_pct + '%' : '—'}</td>
          </tr>
        </tbody>
      </table>`;
  }

  function renderCompanyNews(articles) {
    const panel = document.getElementById('subpanel-news');
    if (!panel) return;

    if (!articles.length) {
      panel.innerHTML = '<p class="text-body-md text-on-surface-variant p-6">No recent news headlines found for this company.</p>';
      return;
    }

    panel.innerHTML = articles
      .map(
        n => `
        <a href="${esc(n.url)}" target="_blank" rel="noopener noreferrer" class="group rounded-xl bg-white/[0.045] hover:bg-white/[0.08] backdrop-blur-2xl border border-white/[0.10] hover:border-primary/40 p-5 flex flex-col justify-between gap-3 transition-all">
          <div class="flex items-start justify-between gap-3">
            <h3 class="font-title text-title-md text-on-surface group-hover:text-primary transition-colors">${esc(n.title)}</h3>
            <span class="material-symbols-outlined text-[18px] text-on-surface-variant group-hover:text-primary shrink-0">open_in_new</span>
          </div>
          <div class="flex items-center justify-between text-label-sm text-on-surface-variant pt-2 border-t border-white/[0.06]">
            <span class="px-2.5 py-0.5 rounded-full bg-white/[0.06] text-on-surface">${esc(n.source)}</span>
            <span>${esc(n.published)}</span>
          </div>
        </a>`
      )
      .join('');
  }

  function setCompanySubtab(tab) {
    state.companySubtab = tab;
    document.querySelectorAll('.company-subtab').forEach(btn => {
      const isAct = btn.getAttribute('data-subtab') === tab;
      btn.classList.toggle('bg-white/[0.14]', isAct);
      btn.classList.toggle('text-on-surface', isAct);
      btn.classList.toggle('text-on-surface-variant', !isAct);
    });

    ['overview', 'ratios', 'peers', 'news'].forEach(key => {
      const panel = document.getElementById(`subpanel-${key}`);
      if (!panel) return;
      panel.classList.toggle('hidden', key !== tab);
    });

    const b = state.companyBundle;
    if (!b) return;

    if (tab === 'ratios') {
      const rc = (b.financials && b.financials.key_ratios_charts) || {};
      const yrs = rc.years || [];
      setTimeout(() => {
        Charts.renderRatioTrend('ratioChartPE', yrs, rc.pe_history || [], 'P/E', '#0A84FF', 'x');
        Charts.renderRatioTrend('ratioChartPB', yrs, rc.pb_history || [], 'P/B', '#5E5CE6', 'x');
        Charts.renderRatioTrend('ratioChartROE', yrs, rc.roe_history || [], 'ROE', '#30D158', '%');
        Charts.renderRatioTrend('ratioChartOPM', yrs, rc.opm_history || [], 'OPM', '#30D158', '%');
      }, 40);
    } else if (tab === 'peers') {
      setTimeout(() => {
        Charts.renderPeersRelative('peersRelativePlotly', (b.peers && b.peers.relative_chart) || []);
      }, 40);
    } else if (tab === 'overview') {
      setTimeout(() => window.dispatchEvent(new Event('resize')), 40);
    }
  }

  function updateCompanyChartModeButtons() {
    const cBtn = document.getElementById('btnCompanyCandle');
    const lBtn = document.getElementById('btnCompanyLine');
    if (cBtn && lBtn) {
      const isCandle = state.companyChartMode === 'candle';
      cBtn.classList.toggle('bg-white/[0.14]', isCandle);
      cBtn.classList.toggle('text-on-surface', isCandle);
      cBtn.classList.toggle('text-on-surface-variant', !isCandle);
      lBtn.classList.toggle('bg-white/[0.14]', !isCandle);
      lBtn.classList.toggle('text-on-surface', !isCandle);
      lBtn.classList.toggle('text-on-surface-variant', isCandle);
    }
  }

  // ---------------------------------------------------------
  // 6. Screen 3: Compare Companies (Live Company / Ticker / BSE Code Search)
  // ---------------------------------------------------------
  function wireComparePicker(inputId, badgeId, suggId, stateKey) {
    const input = document.getElementById(inputId);
    const badge = document.getElementById(badgeId);
    const sugg = document.getElementById(suggId);
    if (!input || !badge || !sugg) return;

    let timer = null;
    input.addEventListener('focus', () => {
      input.select();
    });

    input.addEventListener('input', () => {
      clearTimeout(timer);
      const q = input.value.trim();
      if (!q) {
        sugg.classList.add('hidden');
        return;
      }
      timer = setTimeout(async () => {
        try {
          const data = await apiFetch(`/api/search?q=${encodeURIComponent(q)}&limit=7`);
          const results = data.results || [];
          if (!results.length) {
            sugg.classList.add('hidden');
            return;
          }
          sugg.innerHTML = results
            .map(
              r => `
              <button type="button" data-sym="${esc(r.symbol)}" data-name="${esc(r.name)}" class="cmp-sugg-item w-full px-4 py-2.5 flex items-center justify-between hover:bg-white/[0.08] transition-colors border-b border-white/[0.05] last:border-0 text-left">
                <div class="min-w-0 pr-3">
                  <p class="font-title text-body-md text-on-surface truncate">${esc(r.name)}</p>
                  <p class="font-label text-label-sm text-on-surface-variant">${esc(r.sector || 'NSE / BSE')}</p>
                </div>
                <span class="px-2.5 py-0.5 rounded-full bg-primary/15 border border-primary/30 font-mono text-label-sm text-primary shrink-0">${esc(r.symbol)}</span>
              </button>`
            )
            .join('');
          sugg.classList.remove('hidden');

          sugg.querySelectorAll('.cmp-sugg-item').forEach(btn => {
            btn.addEventListener('click', () => {
              const sym = btn.getAttribute('data-sym');
              const nm = btn.getAttribute('data-name');
              state[stateKey] = sym;
              input.value = nm;
              badge.textContent = sym;
              sugg.classList.add('hidden');
            });
          });
        } catch (_) {}
      }, 180);
    });

    input.addEventListener('keydown', async e => {
      if (e.key === 'Enter') {
        e.preventDefault();
        sugg.classList.add('hidden');
        await resolveCompareInputIfNeeded(inputId, badgeId, stateKey);
        runCompare();
      }
    });
  }

  async function resolveCompareInputIfNeeded(inputId, badgeId, stateKey) {
    const input = document.getElementById(inputId);
    const badge = document.getElementById(badgeId);
    if (!input || !badge) return state[stateKey];
    const q = input.value.trim();
    if (!q) {
      state[stateKey] = '';
      badge.textContent = '';
      return '';
    }

    // If the user typed a fresh ticker, BSE code (e.g. 500325), or company name without clicking the dropdown, resolve it live
    const currentCode = String(state[stateKey] || '').split('.')[0].toUpperCase();
    if (
      state.compareData &&
      ((stateKey === 'cmpSymbolA' && q.toLowerCase() === (state.compareData.company_a.name || '').toLowerCase()) ||
        (stateKey === 'cmpSymbolB' && q.toLowerCase() === (state.compareData.company_b.name || '').toLowerCase()))
    ) {
      return state[stateKey];
    }
    if (q.toUpperCase() === state[stateKey] || q.toUpperCase() === currentCode) {
      return state[stateKey];
    }

    try {
      const data = await apiFetch(`/api/search?q=${encodeURIComponent(q)}&limit=1`);
      if (data.results && data.results.length) {
        state[stateKey] = data.results[0].symbol;
        input.value = data.results[0].name;
        badge.textContent = data.results[0].symbol;
      } else {
        state[stateKey] = q.toUpperCase();
        badge.textContent = q.toUpperCase();
      }
    } catch (_) {}
    return state[stateKey];
  }

  function wireWatchlistSearch() {
    const input = document.getElementById('watchlistSearchInput');
    const sugg = document.getElementById('watchlistSuggestions');
    if (!input || !sugg) return;

    let selectedSym = '';
    let timer = null;

    input.addEventListener('input', () => {
      selectedSym = '';
      clearTimeout(timer);
      const q = input.value.trim();
      if (!q) {
        sugg.classList.add('hidden');
        return;
      }
      timer = setTimeout(async () => {
        try {
          const data = await apiFetch(`/api/search?q=${encodeURIComponent(q)}&limit=7`);
          const results = data.results || [];
          if (!results.length) {
            sugg.classList.add('hidden');
            return;
          }
          sugg.innerHTML = results
            .map(
              r => `
              <button type="button" data-sym="${esc(r.symbol)}" class="watch-sugg-item w-full px-4 py-2.5 flex items-center justify-between hover:bg-white/[0.08] transition-colors border-b border-white/[0.05] last:border-0 text-left">
                <div class="min-w-0 pr-3">
                  <p class="font-title text-body-md text-on-surface truncate">${esc(r.name)}</p>
                  <p class="font-label text-label-sm text-on-surface-variant">${esc(r.sector || 'NSE / BSE')}</p>
                </div>
                <span class="px-2.5 py-0.5 rounded-full bg-primary/15 border border-primary/30 font-mono text-label-sm text-primary shrink-0">${esc(r.symbol)}</span>
              </button>`
            )
            .join('');
          sugg.classList.remove('hidden');

          sugg.querySelectorAll('.watch-sugg-item').forEach(btn => {
            btn.addEventListener('click', () => {
              const sym = btn.getAttribute('data-sym');
              input.value = '';
              sugg.classList.add('hidden');
              if (!state.watchlist.includes(sym)) toggleWatchlistSymbol(sym);
            });
          });
        } catch (_) {}
      }, 180);
    });

    const addFromInput = async () => {
      const q = input.value.trim();
      if (!q) return;
      sugg.classList.add('hidden');
      let sym = selectedSym;
      if (!sym) {
        try {
          const data = await apiFetch(`/api/search?q=${encodeURIComponent(q)}&limit=1`);
          sym = data.results && data.results.length ? data.results[0].symbol : q.toUpperCase();
        } catch (_) {
          sym = q.toUpperCase();
        }
      }
      input.value = '';
      if (sym && !state.watchlist.includes(sym)) toggleWatchlistSymbol(sym);
    };

    input.addEventListener('keydown', e => {
      if (e.key === 'Enter') {
        e.preventDefault();
        addFromInput();
      }
    });
  }

  const COMPARE_SECTOR_PRESETS = {
    IT: ['TCS.NS', 'INFY.NS'],
    BANKING: ['HDFCBANK.NS', 'ICICIBANK.NS'],
    AUTO: ['MARUTI.NS', 'M&M.NS'],
    PHARMA: ['SUNPHARMA.NS', 'CIPLA.NS'],
  };

  function comparePreset(presetKey) {
    let pair = COMPARE_SECTOR_PRESETS[presetKey];
    if (presetKey === 'MOVERS') {
      const movers = state.marketPulse
        ? [...(state.marketPulse.gainers || []), ...(state.marketPulse.losers || [])]
            .filter(m => m && m.symbol)
            .sort((a, b) => Math.abs(b.change_pct || 0) - Math.abs(a.change_pct || 0))
        : [];
      pair = movers.length >= 2 ? [movers[0].symbol, movers[1].symbol] : COMPARE_SECTOR_PRESETS.IT;
    }
    if (!pair || pair.length < 2) return;

    state.cmpSymbolA = pair[0];
    state.cmpSymbolB = pair[1];
    const inpA = document.getElementById('cmpInputA');
    const inpB = document.getElementById('cmpInputB');
    const bdgA = document.getElementById('cmpBadgeA');
    const bdgB = document.getElementById('cmpBadgeB');
    if (inpA) inpA.value = pair[0];
    if (inpB) inpB.value = pair[1];
    if (bdgA) bdgA.textContent = pair[0];
    if (bdgB) bdgB.textContent = pair[1];
    runCompare();
  }

  async function runCompare() {
    await Promise.all([
      resolveCompareInputIfNeeded('cmpInputA', 'cmpBadgeA', 'cmpSymbolA'),
      resolveCompareInputIfNeeded('cmpInputB', 'cmpBadgeB', 'cmpSymbolB'),
    ]);
    const symA = state.cmpSymbolA;
    const symB = state.cmpSymbolB;

    const aiBox = document.getElementById('cmpAiOverview');
    if (!symA || !symB) {
      if (aiBox) aiBox.textContent = 'Search and select any two companies above, then click Compare.';
      return;
    }
    if (aiBox) aiBox.innerHTML = thinkingDotsHtml('Loading comparison');

    try {
      const data = await apiFetch(`/api/compare?a=${encodeURIComponent(symA)}&b=${encodeURIComponent(symB)}&period=${state.cmpTf}`);
      state.compareLoaded = true;
      state.compareData = data;
      state.cmpSymbolA = data.company_a.symbol;
      state.cmpSymbolB = data.company_b.symbol;
      const inpA = document.getElementById('cmpInputA');
      const inpB = document.getElementById('cmpInputB');
      const bdgA = document.getElementById('cmpBadgeA');
      const bdgB = document.getElementById('cmpBadgeB');
      if (inpA) inpA.value = data.company_a.name;
      if (inpB) inpB.value = data.company_b.name;
      if (bdgA) bdgA.textContent = data.company_a.symbol;
      if (bdgB) bdgB.textContent = data.company_b.symbol;
      renderCompareView(data);
    } catch (err) {
      if (aiBox) aiBox.textContent = `Comparison error: ${err.message}`;
    }
  }

  function renderCompareView(data) {
    const ca = data.company_a;
    const cb = data.company_b;

    const fillCard = (sfx, c) => {
      document.getElementById(`cmpTitle${sfx}`).textContent = c.name;
      document.getElementById(`cmpSub${sfx}`).textContent = `${c.symbol} • ${c.sector}`;
      document.getElementById(`cmpPrice${sfx}`).textContent = fmtInr(c.price, 2);
      const retEl = document.getElementById(`cmpRet${sfx}`);
      const up = (c.period_return_pct || 0) >= 0;
      retEl.textContent = `${up ? '+' : ''}${Number(c.period_return_pct || 0).toFixed(2)}% (${state.cmpTf.toUpperCase()})`;
      retEl.className = `font-label text-label-sm ${up ? 'text-success' : 'text-error'}`;
    };

    fillCard('A', ca);
    fillCard('B', cb);

    Charts.renderStockPrice('cmpChartA', ca.history || [], state.cmpChartMode, ca.code);
    Charts.renderStockPrice('cmpChartB', cb.history || [], state.cmpChartMode, cb.code);

    const aiBox = document.getElementById('cmpAiOverview');
    if (aiBox) aiBox.textContent = data.ai_overview || '';

    document.getElementById('cmpThA').textContent = `${ca.name} (${ca.code})`;
    document.getElementById('cmpThB').textContent = `${cb.name} (${cb.code})`;

    const tbody = document.getElementById('cmpTableBody');
    if (tbody) {
      tbody.innerHTML = (data.comparison_table || [])
        .map(row => {
          const isNegA = String(row.val_a || '').trim().startsWith('-');
          const isNegB = String(row.val_b || '').trim().startsWith('-');
          const clsA = isNegA ? 'text-error' : row.winner === 'A' ? 'text-success font-semibold' : 'text-on-surface';
          const clsB = isNegB ? 'text-error' : row.winner === 'B' ? 'text-success font-semibold' : 'text-on-surface';
          return `
            <tr class="hover:bg-white/[0.03] transition-colors">
              <td class="py-3 px-5 text-on-surface-variant font-medium">${esc(row.metric)}</td>
              <td class="py-3 px-5 text-right font-mono ${clsA}">${esc(row.val_a)}</td>
              <td class="py-3 px-5 text-right font-mono ${clsB}">${esc(row.val_b)}</td>
            </tr>`;
        })
        .join('');
    }
  }

  // ---------------------------------------------------------
  // 7. Screen 4: Watchlist (Persisted in Local Storage)
  // ---------------------------------------------------------
  function updateWatchBadge() {
    const badge = document.getElementById('navWatchCount');
    if (!badge) return;
    if (state.watchlist.length > 0) {
      badge.textContent = String(state.watchlist.length);
      badge.classList.remove('hidden');
    } else {
      badge.classList.add('hidden');
    }
  }

  function syncWatchlistButton() {
    const lbl = document.getElementById('watchlistBtnLabel');
    const btn = document.getElementById('watchlistToggleBtn');
    if (!lbl || !btn) return;
    const saved = state.watchlist.includes(state.activeSymbol);
    if (saved) {
      lbl.textContent = '✓ In Watchlist';
      btn.classList.add('border-success/50', 'text-success');
    } else {
      lbl.textContent = '+ Add to Watchlist';
      btn.classList.remove('border-success/50', 'text-success');
    }
  }

  function toggleWatchlistSymbol(sym) {
    if (!sym) return;
    const idx = state.watchlist.indexOf(sym);
    if (idx >= 0) {
      state.watchlist.splice(idx, 1);
    } else {
      state.watchlist.unshift(sym);
    }
    saveJson(STORAGE_KEYS.WATCHLIST, state.watchlist);
    updateWatchBadge();
    syncWatchlistButton();
    if (state.currentView === 'watchlist') renderWatchlist();
  }

  async function renderWatchlist() {
    updateWatchBadge();
    const emptySec = document.getElementById('emptyWatchlist');
    const popSec = document.getElementById('populatedWatchlist');
    const tbody = document.getElementById('watchlistBody');
    if (!emptySec || !popSec || !tbody) return;

    if (!state.watchlist.length) {
      state.watchlistQuotes = [];
      emptySec.classList.remove('hidden');
      popSec.classList.add('hidden');
      return;
    }

    emptySec.classList.add('hidden');
    popSec.classList.remove('hidden');
    tbody.innerHTML = `<tr><td colspan="8" class="py-8 text-center">${thinkingDotsHtml('Loading')}</td></tr>`;

    try {
      const data = await apiFetch('/api/quotes', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ symbols: state.watchlist }),
      });
      const quotes = data.quotes || [];
      state.watchlistQuotes = quotes;
      tbody.innerHTML = quotes
        .map(q => {
          const isUp = (q.change_pct || 0) >= 0;
          const sign = isUp ? '+' : '';
          const cls = isUp ? 'text-success' : 'text-error';
          return `
            <tr class="hover:bg-white/[0.04] transition-colors">
              <td class="py-3.5 px-5">
                <button type="button" onclick="App.openCompany('${esc(q.symbol)}')" class="text-left font-title text-on-surface hover:text-primary transition-colors cursor-pointer">
                  ${esc(q.name)}
                </button>
              </td>
              <td class="py-3.5 px-4 font-mono text-label-sm text-on-surface-variant">${esc(q.symbol)}</td>
              <td class="py-3.5 px-4 text-right font-mono text-on-surface">${fmtInr(q.price)}</td>
              <td class="py-3.5 px-4 text-right font-mono ${cls}">${sign}${Number(q.change_pct || 0).toFixed(2)}%</td>
              <td class="py-3.5 px-4 text-right font-mono text-on-surface-variant">${esc(q.market_cap || '—')}</td>
              <td class="py-3.5 px-4 text-right font-mono ${signedCls(q.pe)}">${q.pe != null ? q.pe + 'x' : '—'}</td>
              <td class="py-3.5 px-4 text-right font-mono ${signedCls(q.roe_pct)}">${q.roe_pct != null ? q.roe_pct + '%' : '—'}</td>
              <td class="py-3.5 px-4 text-right">
                <button type="button" data-rm="${esc(q.symbol)}" class="rm-watch-btn w-7 h-7 rounded-full hover:bg-error/20 text-on-surface-variant hover:text-error inline-flex items-center justify-center transition-colors" aria-label="Remove">
                  ×
                </button>
              </td>
            </tr>`;
        })
        .join('');

      tbody.querySelectorAll('.rm-watch-btn').forEach(btn => {
        btn.addEventListener('click', () => toggleWatchlistSymbol(btn.getAttribute('data-rm')));
      });
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="8" class="py-6 text-center text-error">Failed to refresh quotes: ${esc(err.message)}</td></tr>`;
    }
  }

  // ---------------------------------------------------------
  // 8. Screen 5: Portfolio Tracker (Before & After + Exports)
  // ---------------------------------------------------------
  function renderManualHoldingRows() {
    const wrap = document.getElementById('manualHoldingsRows');
    if (!wrap) return;

    if (!state.portfolioHoldings.length) {
      state.portfolioHoldings.push({ ticker: '', quantity: '', buy_price: '', buy_date: '' });
    }

    wrap.innerHTML = state.portfolioHoldings
      .map(
        (h, idx) => `
        <div class="grid grid-cols-12 gap-2 items-center rounded-lg bg-white/[0.03] border border-white/[0.08] p-2.5">
          <div class="col-span-4">
            <label class="block text-[10px] text-on-surface-variant mb-0.5">Ticker</label>
            <input type="text" data-idx="${idx}" data-field="ticker" value="${esc(h.ticker)}" placeholder="Company or ticker" class="port-row-inp w-full rounded bg-white/[0.06] border border-white/[0.10] px-2.5 py-1.5 font-mono text-label-sm text-on-surface focus:border-primary focus:ring-0">
          </div>
          <div class="col-span-2">
            <label class="block text-[10px] text-on-surface-variant mb-0.5">Qty</label>
            <input type="number" step="any" min="0.01" data-idx="${idx}" data-field="quantity" value="${esc(h.quantity)}" class="port-row-inp w-full rounded bg-white/[0.06] border border-white/[0.10] px-2 py-1.5 font-mono text-label-sm text-on-surface focus:border-primary focus:ring-0">
          </div>
          <div class="col-span-3">
            <label class="block text-[10px] text-on-surface-variant mb-0.5">Buy Price (₹)</label>
            <input type="number" step="any" min="0.01" data-idx="${idx}" data-field="buy_price" value="${esc(h.buy_price)}" class="port-row-inp w-full rounded bg-white/[0.06] border border-white/[0.10] px-2 py-1.5 font-mono text-label-sm text-on-surface focus:border-primary focus:ring-0">
          </div>
          <div class="col-span-2">
            <label class="block text-[10px] text-on-surface-variant mb-0.5">Buy Date</label>
            <input type="date" data-idx="${idx}" data-field="buy_date" value="${esc(h.buy_date || '')}" class="port-row-inp w-full rounded bg-white/[0.06] border border-white/[0.10] px-1.5 py-1.5 font-mono text-[11px] text-on-surface focus:border-primary focus:ring-0">
          </div>
          <div class="col-span-1 flex justify-end pt-3">
            <button type="button" data-rm-idx="${idx}" class="port-rm-row w-7 h-7 rounded-full hover:bg-error/20 text-on-surface-variant hover:text-error flex items-center justify-center">×</button>
          </div>
        </div>`
      )
      .join('');

    wrap.querySelectorAll('.port-row-inp').forEach(inp => {
      inp.addEventListener('change', () => {
        const i = Number(inp.getAttribute('data-idx'));
        const f = inp.getAttribute('data-field');
        if (!state.portfolioHoldings[i]) return;
        state.portfolioHoldings[i][f] = f === 'quantity' || f === 'buy_price' ? Number(inp.value) : inp.value.trim();
        saveJson(STORAGE_KEYS.PORTFOLIO, state.portfolioHoldings);
      });
    });

    wrap.querySelectorAll('.port-rm-row').forEach(btn => {
      btn.addEventListener('click', () => {
        const i = Number(btn.getAttribute('data-rm-idx'));
        if (state.portfolioHoldings.length <= 1) return;
        state.portfolioHoldings.splice(i, 1);
        saveJson(STORAGE_KEYS.PORTFOLIO, state.portfolioHoldings);
        renderManualHoldingRows();
      });
    });
  }

  async function runPortfolioManualAnalysis() {
    const btn = document.getElementById('analyzePortfolioBtn');
    const orig = btn ? btn.textContent : '';
    if (btn) btn.textContent = 'Calculating XIRR & Sharpe...';

    try {
      const validHoldings = state.portfolioHoldings.filter(h => h.ticker && Number(h.quantity) > 0 && Number(h.buy_price) > 0);
      if (!validHoldings.length) {
        alert('Add at least one holding with a company/ticker, quantity and buy price.');
        return;
      }
      validHoldings.forEach(h => {
        if (!h.buy_date) h.buy_date = null;
      });
      saveJson(STORAGE_KEYS.PORTFOLIO, validHoldings);
      const data = await apiFetch('/api/portfolio/analyze', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ holdings: validHoldings, period: state.portTf }),
      });
      applyPortfolioAnalysis(data);
    } catch (err) {
      alert(`Portfolio analysis error: ${err.message}`);
    } finally {
      if (btn) btn.textContent = orig;
    }
  }

  async function loadDemoPortfolio() {
    const btn = document.getElementById('loadDemoBtn');
    const orig = btn ? btn.textContent : '';
    if (btn) btn.textContent = 'Loading ₹1 Cr Portfolio...';
    try {
      const data = await apiFetch(`/api/portfolio/demo?period=${state.portTf}`);
      state.portfolioHoldings = (data.holdings || []).map(h => ({
        ticker: h.symbol,
        quantity: h.quantity,
        buy_price: h.buy_price,
        buy_date: h.buy_date,
      }));
      saveJson(STORAGE_KEYS.PORTFOLIO, state.portfolioHoldings);
      renderManualHoldingRows();
      applyPortfolioAnalysis(data);
    } catch (err) {
      alert(`Could not load demo portfolio: ${err.message}`);
    } finally {
      if (btn) btn.textContent = orig;
    }
  }

  async function handlePortfolioFileUpload(file) {
    if (!file) return;
    const statusTxt = document.getElementById('uploadStatusText');
    if (statusTxt) statusTxt.textContent = `Parsing & analyzing ${file.name}...`;

    const fd = new FormData();
    fd.append('file', file);

    try {
      const res = await fetch(`${API_BASE}/api/portfolio/upload?period=${state.portTf}`, {
        method: 'POST',
        body: fd,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Upload failed (${res.status})`);
      }
      const data = await res.json();
      state.portfolioHoldings = (data.holdings || []).map(h => ({
        ticker: h.symbol,
        quantity: h.quantity,
        buy_price: h.buy_price,
        buy_date: h.buy_date,
      }));
      saveJson(STORAGE_KEYS.PORTFOLIO, state.portfolioHoldings);
      renderManualHoldingRows();
      if (statusTxt) statusTxt.textContent = `Loaded ${file.name} (${state.portfolioHoldings.length} stocks)`;
      applyPortfolioAnalysis(data);
    } catch (err) {
      if (statusTxt) statusTxt.textContent = `Error: ${err.message}`;
    }
  }

  function applyPortfolioAnalysis(data) {
    state.portfolioAnalysis = data;
    document.getElementById('stateBefore').classList.add('hidden');
    document.getElementById('stateAfter').classList.remove('hidden');

    const s = data.summary || {};
    const m = data.advanced_metrics || {};
    const r = data.risk_analysis || {};

    document.getElementById('portInvested').textContent = fmtInr(s.total_investment, 0);
    document.getElementById('portCurrent').textContent = fmtInr(s.current_value, 0);

    const retEl = document.getElementById('portReturn');
    const totalRetInr = Number(s.total_return_inr || 0);
    const totalRetPct = Number(s.total_return_pct || 0);
    const sign = totalRetInr > 0 ? '+' : '';
    retEl.textContent = `${totalRetPct > 0 ? '+' : ''}${totalRetPct.toFixed(2)}% (${sign}${fmtInr(totalRetInr, 0)})`;
    retEl.className = `font-headline text-headline-md mt-1 ${signedCls(totalRetInr)}`;

    const xirrVal = Number(s.xirr_pct || 0);
    const xirrEl = document.getElementById('portXirr');
    xirrEl.textContent = `${xirrVal > 0 ? '+' : ''}${xirrVal.toFixed(2)}%`;
    xirrEl.className = `font-headline text-headline-md mt-1 ${signedCls(xirrVal)}`;

    const outBadge = document.getElementById('portOutperfBadge');
    if (outBadge) {
      const out = Number(s.outperformance_pct || 0);
      outBadge.textContent = `${out > 0 ? '+' : ''}${out.toFixed(2)}% vs NIFTY 50`;
      outBadge.className = `font-label text-label-sm tabular-nums ${signedCls(out)}`;
    }

    // Advanced Metrics — Strict Positive = Green ('text-success'), Negative = Red ('text-error')
    const sharpeEl = document.getElementById('pmSharpe');
    sharpeEl.textContent = fmtNum(m.sharpe_ratio, 2);
    sharpeEl.className = `font-headline text-title-lg mt-1 ${signedCls(m.sharpe_ratio)}`;

    const sortinoEl = document.getElementById('pmSortino');
    sortinoEl.textContent = fmtNum(m.sortino_ratio, 2);
    sortinoEl.className = `font-headline text-title-lg mt-1 ${signedCls(m.sortino_ratio)}`;

    const alphaEl = document.getElementById('pmAlpha');
    const alphaNum = Number(m.alpha_pct || 0);
    alphaEl.textContent = `${alphaNum > 0 ? '+' : ''}${fmtNum(alphaNum, 2)}%`;
    alphaEl.className = `font-headline text-title-lg mt-1 ${signedCls(alphaNum)}`;

    document.getElementById('pmBeta').textContent = fmtNum(m.beta, 2);
    document.getElementById('pmVol').textContent = `${fmtNum(m.std_dev_pct, 2)}%`;

    const maxDdEl = document.getElementById('pmMaxDD');
    maxDdEl.textContent = `${fmtNum(m.max_drawdown_pct, 2)}%`;
    maxDdEl.className = `font-headline text-title-lg mt-1 ${signedCls(m.max_drawdown_pct)}`;

    // Semicircular Risk Gauge Arc (center 90,85, radius 70, angle 180° -> 0°)
    const score = Math.max(5, Math.min(98, Number(r.gauge_score || 50)));
    const theta = Math.PI * (1 - score / 100);
    const endX = (90 + 70 * Math.cos(theta)).toFixed(1);
    const endY = (85 - 70 * Math.sin(theta)).toFixed(1);
    const arcColor = score < 40 ? '#30D158' : score <= 68 ? '#0A84FF' : '#FF453A';
    const arcEl = document.getElementById('riskGaugeArc');
    if (arcEl) {
      arcEl.setAttribute('d', `M20,85 A70,70 0 0,1 ${endX},${endY}`);
      arcEl.setAttribute('stroke', arcColor);
    }
    document.getElementById('riskGaugeLabel').textContent = r.label || 'Moderate Risk';
    document.getElementById('riskDownsideSub').textContent = `Volatility: ${r.volatility_pct}%  •  Downside: ${r.downside_risk_pct}%`;

    // Key AI Insights
    const ul = document.getElementById('portAiInsightsList');
    if (ul) {
      ul.innerHTML = (data.ai_insights || [])
        .map(
          item => `
          <li class="flex items-start gap-2.5">
            <span class="w-1.5 h-1.5 rounded-full bg-success mt-2 shrink-0"></span>
            <span>${esc(item)}</span>
          </li>`
        )
        .join('');
    }

    // Holdings Mark-to-Market Table
    const tbody = document.getElementById('portHoldingsBody');
    if (tbody) {
      tbody.innerHTML = (data.holdings || [])
        .map(h => {
          const up = (h.pnl || 0) >= 0;
          const cls = up ? 'text-success' : 'text-error';
          const sgn = up ? '+' : '';
          return `
            <tr class="hover:bg-white/[0.04] transition-colors">
              <td class="py-3 px-4">
                <button type="button" onclick="App.openCompany('${esc(h.symbol)}')" class="text-left font-title text-on-surface hover:text-primary cursor-pointer">
                  ${esc(h.code)} <span class="block font-normal text-label-sm text-on-surface-variant">${esc(h.name)}</span>
                </button>
              </td>
              <td class="py-3 px-4 text-label-sm text-on-surface-variant">${esc(h.sector)}</td>
              <td class="py-3 px-4 text-right font-mono">${fmtNum(h.quantity, 0)}</td>
              <td class="py-3 px-4 text-right font-mono">${fmtInr(h.buy_price)}</td>
              <td class="py-3 px-4 text-right font-mono">${fmtInr(h.current_price)}</td>
              <td class="py-3 px-4 text-right font-mono font-medium text-on-surface">${fmtInr(h.current_value, 0)}</td>
              <td class="py-3 px-4 text-right font-mono ${cls}">${sgn}${fmtInr(h.pnl, 0)} (${sgn}${Number(h.pnl_pct).toFixed(1)}%)</td>
              <td class="py-3 px-4 text-right font-mono text-primary">${Number(h.weight_pct).toFixed(1)}%</td>
            </tr>`;
        })
        .join('');
    }

    setTimeout(() => {
      Charts.renderPortfolioVsNifty('portPerfPlotly', data.performance_chart);
      Charts.renderSectorDonut('portSectorPlotly', data.sector_allocation);
    }, 50);
  }

  async function downloadPortfolioReport(format = 'csv') {
    try {
      const endpoint = format === 'pdf' ? '/api/portfolio/export/pdf' : '/api/portfolio/export/csv';
      const res = await fetch(`${API_BASE}${endpoint}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ holdings: state.portfolioHoldings, period: state.portTf }),
      });
      if (!res.ok) throw new Error(`Export HTTP ${res.status}`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = format === 'pdf' ? 'EquityLens_Portfolio_Report.pdf' : 'EquityLens_Portfolio_Analytics.csv';
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      alert(`Could not export portfolio ${format.toUpperCase()}: ${err.message}`);
    }
  }

  // ---------------------------------------------------------
  // 9. Screen 6: Investor Notebook (Apple Notes + Local Storage + Smart Links)
  // ---------------------------------------------------------
  const nowStamp = () => new Date().toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
  const smartLinksCache = {};
  let smartLinksTimer = null;
  let sidebarTimer = null;
  let smartLinksReqId = 0;

  function welcomeNote() {
    return {
      id: 'note-welcome',
      title: 'Welcome to your Investor Notebook',
      tag: '#GUIDE',
      body:
        'Use this space for investment theses, earnings observations and personal citations.\n\n' +
        'Smart Links: mention any listed company by its name, NSE ticker, BSE code or a #TAG, and its research terminal plus the latest headlines appear below automatically.\n\n' +
        'Notes are saved privately in this browser — no sign-in needed.',
      updatedAt: nowStamp(),
    };
  }

  function initNotebook() {
    if (!Array.isArray(state.notes)) state.notes = [];
    // Migrate away from old company-specific starter notes
    state.notes = state.notes.filter(
      n => !(n.id === 'note-1' && String(n.title || '').startsWith('Reliance Industries — New Energy'))
    );
    state.notes.forEach(n => {
      if (n.id === 'note-2' && String(n.title || '').startsWith('Core ₹1 Cr Portfolio')) {
        n.title = 'Portfolio Risk Rebalancing Rules';
      }
    });
    if (!state.notes.length) {
      state.notes = [
        welcomeNote(),
        {
          id: 'note-2',
          title: 'Portfolio Risk Rebalancing Rules',
          tag: '#PORTFOLIO',
          body: 'Target portfolio Sharpe Ratio > 1.15 and Beta below 1.05 vs NIFTY 50. Cap single-sector allocation at 35% and review quarterly XIRR attribution before earnings season.',
          updatedAt: nowStamp(),
        },
      ];
    }
    saveJson(STORAGE_KEYS.NOTEBOOK, state.notes);
    state.activeNoteId = state.notes[0].id;
    renderNotesSidebar();
    loadNoteIntoEditor(state.activeNoteId);
  }

  function renderTagFilters() {
    const wrap = document.getElementById('noteTagFilters');
    if (!wrap) return;
    const tags = Array.from(new Set(state.notes.map(n => (n.tag || '').toUpperCase()).filter(Boolean))).sort();
    if (state.activeTagFilter !== 'ALL' && !tags.includes(state.activeTagFilter)) state.activeTagFilter = 'ALL';
    const pill = (val, label) => {
      const act = state.activeTagFilter === val;
      return `<button type="button" data-tag="${esc(val)}" class="tag-filter px-2.5 py-1 rounded-full font-mono text-label-sm transition-colors ${
        act ? 'bg-white/[0.14] text-on-surface' : 'bg-white/[0.05] text-on-surface-variant hover:text-on-surface'
      }">${esc(label)}</button>`;
    };
    wrap.innerHTML = pill('ALL', 'All') + tags.map(t => pill(t, t)).join('');
  }

  function renderNotesSidebar() {
    renderTagFilters();
    const listEl = document.getElementById('notesList');
    if (!listEl) return;
    const q = ((document.getElementById('noteSearchInput') || {}).value || '').trim().toLowerCase();

    const filtered = state.notes.filter(n => {
      const tagOk = state.activeTagFilter === 'ALL' || (n.tag || '').toUpperCase() === state.activeTagFilter;
      const qOk =
        !q ||
        (n.title || '').toLowerCase().includes(q) ||
        (n.body || '').toLowerCase().includes(q) ||
        (n.tag || '').toLowerCase().includes(q);
      // Always keep the note being edited visible so the list never "jumps away" while typing
      return (tagOk && qOk) || n.id === state.activeNoteId;
    });

    if (!filtered.length) {
      listEl.innerHTML = '<p class="text-body-md text-on-surface-variant py-6 text-center">No matching notes.</p>';
      return;
    }

    listEl.innerHTML = filtered
      .map(n => {
        const isAct = n.id === state.activeNoteId;
        const cls = isAct
          ? 'bg-primary/15 border-primary/40'
          : 'bg-white/[0.03] hover:bg-white/[0.07] border-white/[0.07]';
        return `
          <button type="button" data-nid="${esc(n.id)}" class="note-item w-full rounded-lg border ${cls} p-3 text-left flex flex-col gap-1 transition-colors cursor-pointer">
            <div class="flex items-center justify-between gap-2">
              <p class="font-title text-body-md text-on-surface truncate">${esc(n.title || 'Untitled Note')}</p>
              ${n.tag ? `<span class="font-mono text-[10px] text-primary shrink-0">${esc(n.tag)}</span>` : ''}
            </div>
            <p class="font-body text-label-sm text-on-surface-variant line-clamp-2">${esc(n.body || 'Empty note...')}</p>
            <span class="font-mono text-[10px] text-on-surface-variant/70 mt-0.5">${esc(n.updatedAt || '')}</span>
          </button>`;
      })
      .join('');

    listEl.querySelectorAll('.note-item').forEach(btn => {
      btn.addEventListener('click', () => {
        state.activeNoteId = btn.getAttribute('data-nid');
        renderNotesSidebar();
        loadNoteIntoEditor(state.activeNoteId);
      });
    });
  }

  function loadNoteIntoEditor(noteId) {
    const note = state.notes.find(n => n.id === noteId);
    const titleInp = document.getElementById('editorTitle');
    const bodyInp = document.getElementById('editorBody');
    const tagInp = document.getElementById('editorTagInput');
    const tsEl = document.getElementById('noteTimestamp');
    if (!titleInp || !bodyInp || !tagInp) return;

    if (!note) {
      titleInp.value = '';
      bodyInp.value = '';
      tagInp.value = '';
      if (tsEl) tsEl.textContent = '—';
      return;
    }

    titleInp.value = note.title || '';
    bodyInp.value = note.body || '';
    tagInp.value = note.tag || '';
    if (tsEl) tsEl.textContent = note.updatedAt || 'Just now';
    scheduleSmartLinks(0);
  }

  function scheduleSmartLinks(delayMs = 1200) {
    clearTimeout(smartLinksTimer);
    smartLinksTimer = setTimeout(refreshSmartLinks, delayMs);
  }

  async function refreshSmartLinks() {
    const wrap = document.getElementById('noteSmartLinks');
    const status = document.getElementById('noteLinksStatus');
    if (!wrap) return;
    const title = (document.getElementById('editorTitle') || {}).value || '';
    const body = (document.getElementById('editorBody') || {}).value || '';
    const tag = (document.getElementById('editorTagInput') || {}).value || '';
    const key = `${title}\u0001${tag}\u0001${body}`;

    const emptyHtml =
      '<p class="font-body text-label-lg text-on-surface-variant">Mention any listed company by name, NSE ticker, BSE code or #TAG — its research terminal and latest news will appear here automatically.</p>';

    if ((title + body + tag).trim().length < 2) {
      wrap.innerHTML = emptyHtml;
      if (status) status.textContent = '';
      return;
    }

    let companies = smartLinksCache[key];
    if (!companies) {
      const reqId = ++smartLinksReqId;
      if (status) status.innerHTML = thinkingDotsHtml('Detecting');
      try {
        const data = await apiFetch('/api/notebook/smart-links', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ title, body, tag }),
        });
        companies = data.companies || [];
        smartLinksCache[key] = companies;
      } catch (_) {
        companies = [];
      }
      if (reqId !== smartLinksReqId) return; // a newer request superseded this one
    }

    if (status) status.textContent = companies.length ? `${companies.length} detected` : '';
    if (!companies.length) {
      wrap.innerHTML = emptyHtml;
      return;
    }

    wrap.innerHTML = companies
      .map(c => {
        const cls = signedCls(c.change_pct, 'text-on-surface-variant');
        const sign = c.change_pct > 0 ? '+' : '';
        const newsHtml = (c.news || [])
          .map(
            n => `
            <a href="${esc(n.url)}" target="_blank" rel="noopener noreferrer" class="group flex items-start justify-between gap-2 pl-3 border-l border-white/[0.10] hover:border-primary/60 transition-colors">
              <span class="font-body text-label-lg text-on-surface-variant group-hover:text-on-surface line-clamp-1">${esc(n.title)}</span>
              <span class="font-label text-[10px] text-on-surface-variant/70 shrink-0">${esc(n.source)} • ${esc(n.published)}</span>
            </a>`
          )
          .join('');
        return `
          <div class="rounded-lg bg-white/[0.03] border border-white/[0.08] p-3 flex flex-col gap-2">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div class="flex items-center gap-2 min-w-0">
                <span class="px-2 py-0.5 rounded-full bg-primary/15 border border-primary/30 font-mono text-label-sm text-primary shrink-0">${esc(c.code)}</span>
                <span class="font-title text-body-md text-on-surface truncate">${esc(c.name)}</span>
                <span class="font-mono text-label-sm text-on-surface tabular-nums">${fmtInr(c.price)}</span>
                <span class="font-mono text-label-sm tabular-nums ${cls}">${sign}${Number(c.change_pct || 0).toFixed(2)}%</span>
              </div>
              <button type="button" onclick="App.openCompany('${esc(c.symbol)}')" class="px-3 py-1 rounded-full bg-white/[0.05] border border-white/[0.10] font-label text-label-sm text-primary hover:bg-white/[0.09] shrink-0">Open Terminal ↗</button>
            </div>
            ${newsHtml ? `<div class="flex flex-col gap-1.5">${newsHtml}</div>` : ''}
          </div>`;
      })
      .join('');
  }

  function persistActiveNote() {
    const note = state.notes.find(n => n.id === state.activeNoteId);
    if (!note) return;
    note.title = document.getElementById('editorTitle').value;
    note.body = document.getElementById('editorBody').value;
    let rawTag = document.getElementById('editorTagInput').value.trim().toUpperCase();
    if (rawTag && !rawTag.startsWith('#')) rawTag = '#' + rawTag;
    note.tag = rawTag;
    note.updatedAt = nowStamp();
    document.getElementById('noteTimestamp').textContent = note.updatedAt;
    saveJson(STORAGE_KEYS.NOTEBOOK, state.notes);
    // Debounced sidebar refresh keeps typing smooth (no flicker / jumping)
    clearTimeout(sidebarTimer);
    sidebarTimer = setTimeout(renderNotesSidebar, 350);
    scheduleSmartLinks(1200);
  }

  // ---------------------------------------------------------
  // 10. Floating 'Alpha' (α) AI Copilot (Hover Expand + Clean Toggle)
  // ---------------------------------------------------------
  function buildScreenContext() {
    const view = state.currentView;
    let visible = { tab: view };

    if (view === 'home') {
      if (state.marketPulse) {
        visible = {
          tab: 'Homepage Market Pulse',
          is_empty: false,
          nifty_50: {
            price: state.marketPulse.nifty && state.marketPulse.nifty.price,
            change_pct: state.marketPulse.nifty && state.marketPulse.nifty.change_pct,
          },
          active_movers_tab: state.moversTab,
          top_gainers: (state.marketPulse.gainers || []).map(g => `${g.code} (${g.formatted_price}, ${g.change_pct}%)`),
          top_losers: (state.marketPulse.losers || []).map(l => `${l.code} (${l.formatted_price}, ${l.change_pct}%)`),
          sectors: state.marketPulse.sectors || [],
          latest_headlines: (state.marketPulse.news || []).slice(0, 4).map(n => `${n.title} (${n.source})`),
        };
      } else {
        visible = { tab: 'Homepage Market Pulse', is_empty: true, status: 'Homepage is still loading live market data.' };
      }
    } else if (view === 'company') {
      if (state.companyBundle) {
        const b = state.companyBundle;
        const fin = b.financials || {};
        visible = {
          tab: 'Company Research Terminal',
          active_subtab: state.companySubtab,
          is_empty: false,
          active_symbol: b.symbol,
          name: b.name,
          sector: b.sector,
          industry: b.industry,
          price: b.price,
          change_pct: b.change_pct,
          hero_kpis: b.hero_kpis,
          sparkline_kpis: (fin.sparkline_kpis || []).map(k => ({ label: k.label, value: k.formatted, yoy_pct: k.yoy_pct })),
          growth_cards: fin.growth_cards,
          shareholding: fin.shareholding_pattern,
          peers: (b.peers && b.peers.peers) || [],
          ai_report: b.ai_report,
          latest_news: (b.news || []).slice(0, 4).map(n => `${n.title} (${n.source})`),
        };
      } else {
        visible = { tab: 'Company Research Terminal', is_empty: true, status: 'No company is currently loaded on screen.' };
      }
    } else if (view === 'compare') {
      if (state.compareData && state.compareData.company_a && state.compareData.company_b) {
        const cd = state.compareData;
        visible = {
          tab: 'Compare Companies',
          is_empty: false,
          company_a: { symbol: cd.company_a.symbol, name: cd.company_a.name, price: cd.company_a.price, kpis: cd.company_a.hero_kpis },
          company_b: { symbol: cd.company_b.symbol, name: cd.company_b.name, price: cd.company_b.price, kpis: cd.company_b.hero_kpis },
          comparison_table: cd.comparison_table,
        };
      } else {
        visible = {
          tab: 'Compare Companies',
          is_empty: true,
          status: 'The Compare Companies screen is currently empty—no two companies have been compared yet.',
        };
      }
    } else if (view === 'watchlist') {
      if (!state.watchlist || !state.watchlist.length) {
        visible = {
          tab: 'Watchlist',
          is_empty: true,
          stocks_count: 0,
          status: 'The user is on the Watchlist screen and their Watchlist is completely EMPTY right now (0 stocks added). Only the "Your Watchlist is Empty" message and the search bar are visible on screen.',
        };
      } else {
        visible = {
          tab: 'Watchlist',
          is_empty: false,
          stocks_count: state.watchlist.length,
          watchlist_stocks: state.watchlistQuotes.length ? state.watchlistQuotes : state.watchlist,
        };
      }
    } else if (view === 'portfolio') {
      const afterEl = document.getElementById('stateAfter');
      const isShowingResults = state.portfolioAnalysis && afterEl && !afterEl.classList.contains('hidden');
      if (!isShowingResults) {
        visible = {
          tab: 'Portfolio Tracker (Add Your Portfolio Setup Screen)',
          is_empty: true,
          status: 'The user is currently on the "Add Your Portfolio" input screen—no analyzed portfolio dashboard is displayed on screen right now. They can upload an Excel/CSV file, load the Demo ₹1 Cr portfolio, or enter stocks manually.',
        };
      } else {
        const pa = state.portfolioAnalysis;
        visible = {
          tab: 'Portfolio Tracker (Analyzed Portfolio Overview)',
          is_empty: false,
          summary: pa.summary,
          advanced_metrics: pa.advanced_metrics,
          risk_analysis: pa.risk_analysis,
          sector_allocation: pa.sector_allocation,
          holdings: (pa.holdings || []).map(h => ({
            symbol: h.symbol,
            name: h.name,
            sector: h.sector,
            qty: h.quantity,
            buy_price: h.buy_price,
            current_price: h.current_price,
            current_value: h.current_value,
            pnl_inr: h.pnl,
            pnl_pct: h.pnl_pct,
            weight_pct: h.weight_pct,
          })),
        };
      }
    } else if (view === 'notebook') {
      const activeNote = (state.notes || []).find(n => n.id === state.activeNoteId);
      const isBlank = !activeNote || (!(activeNote.title || '').trim() && !(activeNote.body || '').trim());
      visible = {
        tab: 'Investor Notebook',
        is_empty: isBlank,
        currently_open_note: isBlank
          ? 'Blank untitled note is currently open in the editor.'
          : { title: activeNote.title, tag: activeNote.tag, body: (activeNote.body || '').slice(0, 1200) },
        total_notes_in_sidebar: (state.notes || []).length,
      };
    }

    const background = {};
    if (view !== 'portfolio' && state.portfolioAnalysis) {
      background.loaded_portfolio_in_other_tab = {
        summary: state.portfolioAnalysis.summary,
        advanced_metrics: state.portfolioAnalysis.advanced_metrics,
      };
    }
    if (view !== 'watchlist' && state.watchlist && state.watchlist.length) {
      background.saved_watchlist_in_other_tab = state.watchlist;
    }

    return {
      active_screen: view,
      currently_visible_on_screen: visible,
      background_other_tabs: background,
    };
  }

  function setAlphaOpen(open) {
    const card = document.getElementById('alphaCard');
    if (!card) return;
    if (open) {
      card.classList.remove('hidden');
      const inp = document.getElementById('alphaInput');
      if (inp) setTimeout(() => inp.focus(), 40);
    } else {
      card.classList.add('hidden');
      state.alphaJustClosedUntil = Date.now() + 500;
    }
  }

  async function sendAlphaMessage(rawText) {
    const msg = (rawText || '').trim();
    if (!msg || state.alphaBusy) return;
    setAlphaOpen(true);

    const box = document.getElementById('alphaMessages');
    const inp = document.getElementById('alphaInput');
    if (inp) inp.value = '';

    // Append User Bubble
    const userDiv = document.createElement('div');
    userDiv.className = 'self-end max-w-[86%] px-3.5 py-2.5 rounded-xl bg-primary text-on-primary text-body-md';
    userDiv.textContent = msg;
    box.appendChild(userDiv);

    // Append 3-Dot Dancing Thinking Bubble
    const thinkDiv = document.createElement('div');
    thinkDiv.className = 'p-3 rounded-xl bg-white/[0.05] border border-white/[0.08] text-on-surface';
    thinkDiv.innerHTML = thinkingDotsHtml('Thinking');
    box.appendChild(thinkDiv);
    box.scrollTop = box.scrollHeight;

    state.alphaBusy = true;
    try {
      const resp = await apiFetch('/api/alpha/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: msg,
          history: state.alphaHistory.slice(-14),
          screen_context: buildScreenContext(),
        }),
      });
      const reply = resp.reply || 'Unable to generate response right now.';
      thinkDiv.textContent = reply;
      state.alphaHistory.push({ role: 'user', content: msg }, { role: 'assistant', content: reply });
    } catch (err) {
      thinkDiv.textContent = `Alpha encountered a connection issue: ${err.message}`;
    } finally {
      state.alphaBusy = false;
      box.scrollTop = box.scrollHeight;
    }
  }

  // ---------------------------------------------------------
  // 11. Event Binding & Initialization
  // ---------------------------------------------------------
  function bindEvents() {
    wireSearchBox('heroSearchForm', 'heroSearchInput', 'heroSuggestions');
    wireSearchBox('topSearchForm', 'topSearchInput', 'topSuggestions');
    wireComparePicker('cmpInputA', 'cmpBadgeA', 'cmpSuggA', 'cmpSymbolA');
    wireComparePicker('cmpInputB', 'cmpBadgeB', 'cmpSuggB', 'cmpSymbolB');
    wireWatchlistSearch();

    document.addEventListener('click', e => {
      const accBtn = document.getElementById('accountBtn');
      const accMenu = document.getElementById('accountMenu');
      if (accBtn && accMenu && !accBtn.contains(e.target) && !accMenu.contains(e.target)) {
        accMenu.classList.add('hidden');
      }
      if (
        !e.target.closest('#heroSearchForm') &&
        !e.target.closest('#topSearchForm') &&
        !e.target.closest('#cmpInputA') &&
        !e.target.closest('#cmpSuggA') &&
        !e.target.closest('#cmpInputB') &&
        !e.target.closest('#cmpSuggB') &&
        !e.target.closest('#watchlistSearchInput') &&
        !e.target.closest('#watchlistSuggestions')
      ) {
        hideAllSuggestions();
      }
    });

    // Account Menu & Profile Modal
    const accBtn = document.getElementById('accountBtn');
    const accMenu = document.getElementById('accountMenu');
    if (accBtn && accMenu) {
      accBtn.addEventListener('click', () => accMenu.classList.toggle('hidden'));
    }

    const profModal = document.getElementById('profileModal');
    const profOpt = document.getElementById('profileOptionBtn');
    const closeProf = document.getElementById('closeProfileModal');
    const prefChart = document.getElementById('prefChartStyle');
    if (prefChart) {
      prefChart.value = state.prefs.chartStyle || 'candle';
      prefChart.addEventListener('change', () => {
        state.prefs.chartStyle = prefChart.value;
        state.companyChartMode = prefChart.value;
        state.cmpChartMode = prefChart.value;
        saveJson(STORAGE_KEYS.PREFS, state.prefs);
      });
    }
    if (profOpt && profModal) {
      profOpt.addEventListener('click', () => {
        if (accMenu) accMenu.classList.add('hidden');
        profModal.classList.remove('hidden');
      });
    }
    if (closeProf && profModal) {
      closeProf.addEventListener('click', () => profModal.classList.add('hidden'));
      profModal.addEventListener('click', e => {
        if (e.target === profModal) profModal.classList.add('hidden');
      });
    }

    // Homepage Timeframes & Movers Toggle
    document.querySelectorAll('.nifty-tf').forEach(btn => {
      btn.addEventListener('click', async () => {
        const tf = btn.getAttribute('data-tf');
        state.niftyTf = tf;
        document.querySelectorAll('.nifty-tf').forEach(b => {
          const act = b === btn;
          b.classList.toggle('bg-white/[0.14]', act);
          b.classList.toggle('text-on-surface', act);
          b.classList.toggle('text-on-surface-variant', !act);
        });
        try {
          const hData = await apiFetch(`/api/company/%5ENSEI/history?period=${tf}`);
          const hist = hData.history || [];
          const isUp = hist.length >= 2 ? hist[hist.length - 1].close >= hist[0].close : true;
          Charts.renderNiftyArea('homeNiftyChart', hist, isUp);
        } catch (_) {}
      });
    });

    const btnGainers = document.getElementById('btnGainers');
    const btnLosers = document.getElementById('btnLosers');
    if (btnGainers && btnLosers) {
      btnGainers.addEventListener('click', () => {
        state.moversTab = 'gainers';
        btnGainers.className = 'px-3 py-1 rounded-full bg-white/[0.14] text-success font-label text-label-sm transition-colors';
        btnLosers.className = 'px-3 py-1 rounded-full text-on-surface-variant hover:text-error font-label text-label-sm transition-colors';
        renderHomeMovers();
      });
      btnLosers.addEventListener('click', () => {
        state.moversTab = 'losers';
        btnLosers.className = 'px-3 py-1 rounded-full bg-white/[0.14] text-error font-label text-label-sm transition-colors';
        btnGainers.className = 'px-3 py-1 rounded-full text-on-surface-variant hover:text-success font-label text-label-sm transition-colors';
        renderHomeMovers();
      });
    }

    // Company Terminal Controls
    document.querySelectorAll('.company-subtab').forEach(btn => {
      btn.addEventListener('click', () => setCompanySubtab(btn.getAttribute('data-subtab')));
    });

    document.getElementById('watchlistToggleBtn')?.addEventListener('click', () => {
      toggleWatchlistSymbol(state.activeSymbol);
    });

    document.getElementById('exportCompanyPdfBtn')?.addEventListener('click', () => {
      if (!state.activeSymbol) return;
      window.open(`${API_BASE}/api/company/${encodeURIComponent(state.activeSymbol)}/export/pdf`, '_blank');
    });

    document.getElementById('regenCompanyAiBtn')?.addEventListener('click', async () => {
      if (!state.activeSymbol) return;
      const grid = document.getElementById('companyAiCardsGrid');
      if (grid) {
        grid.innerHTML = `<div class="col-span-full rounded-xl bg-white/[0.045] border border-white/[0.10] p-6">${thinkingDotsHtml('Extracting insights')}</div>`;
      }
      try {
        const res = await apiFetch(`/api/company/${encodeURIComponent(state.activeSymbol)}/ai-memo`, { method: 'POST' });
        if (state.companyBundle) state.companyBundle.ai_report = res.ai_report;
        renderCompanyAiCards(res.ai_report || {});
      } catch (err) {
        if (state.companyBundle) renderCompanyAiCards(state.companyBundle.ai_report || {});
      }
    });

    document.querySelectorAll('.company-tf').forEach(btn => {
      btn.addEventListener('click', async () => {
        const tf = btn.getAttribute('data-ctf');
        state.companyTf = tf;
        document.querySelectorAll('.company-tf').forEach(b => {
          const act = b === btn;
          b.classList.toggle('bg-white/[0.14]', act);
          b.classList.toggle('text-on-surface', act);
          b.classList.toggle('text-on-surface-variant', !act);
        });
        if (!state.activeSymbol) return;
        try {
          const h = await apiFetch(`/api/company/${encodeURIComponent(state.activeSymbol)}/history?period=${tf}`);
          if (state.companyBundle) state.companyBundle.history = h.history || [];
          Charts.renderStockPrice('companyMainPlotly', h.history || [], state.companyChartMode, state.activeSymbol);
        } catch (_) {}
      });
    });

    document.getElementById('btnCompanyCandle')?.addEventListener('click', () => {
      state.companyChartMode = 'candle';
      updateCompanyChartModeButtons();
      if (state.companyBundle) {
        Charts.renderStockPrice('companyMainPlotly', state.companyBundle.history || [], 'candle', state.companyBundle.code);
      }
    });
    document.getElementById('btnCompanyLine')?.addEventListener('click', () => {
      state.companyChartMode = 'line';
      updateCompanyChartModeButtons();
      if (state.companyBundle) {
        Charts.renderStockPrice('companyMainPlotly', state.companyBundle.history || [], 'line', state.companyBundle.code);
      }
    });

    // Compare Companies Controls
    document.getElementById('compareRunBtn')?.addEventListener('click', runCompare);
    document.querySelectorAll('.cmp-tf').forEach(btn => {
      btn.addEventListener('click', () => {
        state.cmpTf = btn.getAttribute('data-cmptf');
        document.querySelectorAll('.cmp-tf').forEach(b => {
          const act = b === btn;
          b.classList.toggle('bg-white/[0.14]', act);
          b.classList.toggle('text-on-surface', act);
          b.classList.toggle('text-on-surface-variant', !act);
        });
        runCompare();
      });
    });
    document.getElementById('cmpCandleBtn')?.addEventListener('click', () => {
      state.cmpChartMode = 'candle';
      document.getElementById('cmpCandleBtn').className = 'px-3 py-1 rounded-full bg-white/[0.14] text-on-surface font-label text-label-sm';
      document.getElementById('cmpLineBtn').className = 'px-3 py-1 rounded-full text-on-surface-variant font-label text-label-sm';
      if (state.compareData) renderCompareView(state.compareData);
    });
    document.getElementById('cmpLineBtn')?.addEventListener('click', () => {
      state.cmpChartMode = 'line';
      document.getElementById('cmpLineBtn').className = 'px-3 py-1 rounded-full bg-white/[0.14] text-on-surface font-label text-label-sm';
      document.getElementById('cmpCandleBtn').className = 'px-3 py-1 rounded-full text-on-surface-variant font-label text-label-sm';
      if (state.compareData) renderCompareView(state.compareData);
    });

    // Portfolio Tracker Controls
    document.getElementById('addAnotherStockBtn')?.addEventListener('click', () => {
      state.portfolioHoldings.push({ ticker: '', quantity: '', buy_price: '', buy_date: '' });
      saveJson(STORAGE_KEYS.PORTFOLIO, state.portfolioHoldings);
      renderManualHoldingRows();
    });
    document.getElementById('analyzePortfolioBtn')?.addEventListener('click', runPortfolioManualAnalysis);
    document.getElementById('loadDemoBtn')?.addEventListener('click', loadDemoPortfolio);
    document.getElementById('downloadSampleTplBtn')?.addEventListener('click', () => {
      window.open(`${API_BASE}/api/portfolio/sample-template`, '_blank');
    });

    const fileInp = document.getElementById('portfolioFileInput');
    document.getElementById('triggerUploadBtn')?.addEventListener('click', () => fileInp && fileInp.click());
    fileInp?.addEventListener('change', () => {
      if (fileInp.files && fileInp.files[0]) handlePortfolioFileUpload(fileInp.files[0]);
    });

    const dropZone = document.getElementById('portfolioDropZone');
    if (dropZone) {
      dropZone.addEventListener('dragover', e => {
        e.preventDefault();
        dropZone.classList.add('border-primary');
      });
      dropZone.addEventListener('dragleave', () => dropZone.classList.remove('border-primary'));
      dropZone.addEventListener('drop', e => {
        e.preventDefault();
        dropZone.classList.remove('border-primary');
        if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) {
          handlePortfolioFileUpload(e.dataTransfer.files[0]);
        }
      });
    }

    document.getElementById('editHoldingsBtn')?.addEventListener('click', () => {
      document.getElementById('stateAfter').classList.add('hidden');
      document.getElementById('stateBefore').classList.remove('hidden');
    });
    document.getElementById('exportPortCsvBtn')?.addEventListener('click', () => downloadPortfolioReport('csv'));
    document.getElementById('exportPortPdfBtn')?.addEventListener('click', () => downloadPortfolioReport('pdf'));

    document.querySelectorAll('.port-tf').forEach(btn => {
      btn.addEventListener('click', async () => {
        state.portTf = btn.getAttribute('data-ptf');
        document.querySelectorAll('.port-tf').forEach(b => {
          const act = b === btn;
          b.classList.toggle('bg-white/[0.14]', act);
          b.classList.toggle('text-on-surface', act);
          b.classList.toggle('text-on-surface-variant', !act);
        });
        await runPortfolioManualAnalysis();
      });
    });

    // Notebook Controls
    document.getElementById('newNoteBtn')?.addEventListener('click', () => {
      const nn = {
        id: 'note-' + Date.now(),
        title: '',
        tag: '',
        body: '',
        updatedAt: nowStamp(),
      };
      state.notes.unshift(nn);
      state.activeNoteId = nn.id;
      state.activeTagFilter = 'ALL';
      const searchInp = document.getElementById('noteSearchInput');
      if (searchInp) searchInp.value = '';
      saveJson(STORAGE_KEYS.NOTEBOOK, state.notes);
      renderNotesSidebar();
      loadNoteIntoEditor(nn.id);
      document.getElementById('editorTitle')?.focus();
    });

    document.getElementById('deleteNoteBtn')?.addEventListener('click', () => {
      if (!state.activeNoteId) return;
      state.notes = state.notes.filter(n => n.id !== state.activeNoteId);
      if (!state.notes.length) {
        state.notes.push({
          id: 'note-' + Date.now(),
          title: 'Untitled Research Note',
          tag: '',
          body: '',
          updatedAt: 'Just now',
        });
      }
      state.activeNoteId = state.notes[0].id;
      saveJson(STORAGE_KEYS.NOTEBOOK, state.notes);
      renderNotesSidebar();
      loadNoteIntoEditor(state.activeNoteId);
    });

    ['editorTitle', 'editorBody', 'editorTagInput'].forEach(id => {
      document.getElementById(id)?.addEventListener('input', persistActiveNote);
    });
    document.getElementById('noteSearchInput')?.addEventListener('input', renderNotesSidebar);

    // Dynamic tag filter pills (built from your own note tags)
    document.getElementById('noteTagFilters')?.addEventListener('click', e => {
      const btn = e.target.closest('.tag-filter');
      if (!btn) return;
      state.activeTagFilter = btn.getAttribute('data-tag');
      renderNotesSidebar();
    });

    // Floating Alpha (α) Orb: Hover expands open; clicking strictly toggles open/closed!
    const orb = document.getElementById('alphaOrb');
    const card = document.getElementById('alphaCard');
    if (orb && card) {
      orb.addEventListener('mouseenter', () => {
        if (Date.now() < state.alphaJustClosedUntil) return;
        if (card.classList.contains('hidden')) {
          setAlphaOpen(true);
        }
      });
      orb.addEventListener('click', e => {
        e.stopPropagation();
        const isHidden = card.classList.contains('hidden');
        setAlphaOpen(isHidden);
      });
    }
    document.getElementById('alphaCloseBtn')?.addEventListener('click', e => {
      e.stopPropagation();
      setAlphaOpen(false);
    });
    document.getElementById('alphaForm')?.addEventListener('submit', e => {
      e.preventDefault();
      const inp = document.getElementById('alphaInput');
      if (inp && inp.value.trim()) sendAlphaMessage(inp.value);
    });
  }

  async function init() {
    bindEvents();
    syncTimeframePills();
    updateLiveBadges();
    updateWatchBadge();
    renderManualHoldingRows();
    initNotebook();

    // Load stock directory + ticker tape + market pulse in parallel
    apiFetch('/api/directory')
      .then(d => {
        state.directory = d.stocks || [];
      })
      .catch(() => {});

    loadTickerTape();
    loadMarketPulse();
    scheduleNextLivePoll();

    // Refresh ticker tape silently (every 15s during market hours, 90s when closed)
    setInterval(() => {
      if (!document.hidden) loadTickerTape();
    }, 15000);
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) {
        loadTickerTape();
        pollLiveMarketTick();
      }
    });
  }

  document.addEventListener('DOMContentLoaded', init);

  return {
    navigate,
    openCompany,
    comparePreset,
    askAlphaQuick: q => sendAlphaMessage(q),
  };
})();
