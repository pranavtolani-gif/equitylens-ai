/**
 * EquityLens AI V2 — Institutional Interactive Plotly Chart Engine
 * Styled in Apple Dark Liquid Glass (#0A84FF, #30D158, #FF453A, #5E5CE6, transparent glass canvas).
 */

window.Charts = (function () {
  const BASE_FONT = { family: 'Inter, -apple-system, BlinkMacSystemFont, sans-serif', color: '#8E8E93', size: 11 };
  const PLOTLY_CONFIG = { responsive: true, displaylogo: false, modeBarButtonsToRemove: ['lasso2d', 'select2d', 'autoScale2d'] };
  const GRID_COLOR = 'rgba(255,255,255,0.06)';
  const HOVER_LABEL = {
    bgcolor: '#161A22',
    bordercolor: 'rgba(255,255,255,0.18)',
    font: { family: 'Inter, -apple-system, sans-serif', size: 12, color: '#F5F5F7' },
  };

  function renderNiftyArea(elId, history, isUp = true) {
    const el = document.getElementById(elId);
    if (!el || !history || !history.length) return;

    const dates = history.map(d => d.date);
    const closes = history.map(d => d.close);
    const lineColor = isUp ? '#30D158' : '#FF453A';
    const fillColor = isUp ? 'rgba(48, 209, 88, 0.16)' : 'rgba(255, 69, 58, 0.16)';

    const trace = {
      x: dates,
      y: closes,
      type: 'scatter',
      mode: 'lines',
      line: { color: lineColor, width: 2.2 },
      fill: 'tozeroy',
      fillcolor: fillColor,
      hovertemplate: '<b>%{x}</b><br>NIFTY 50: %{y:,.2f}<extra></extra>',
    };

    const minY = Math.min(...closes);
    const maxY = Math.max(...closes);
    const pad = (maxY - minY) * 0.12 || 15;
    const lastClose = closes[closes.length - 1];
    const isIntraday = String(dates[0] || '').includes(':') && !String(dates[0] || '').includes('-');

    const layout = {
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)',
      font: BASE_FONT,
      uirevision: isIntraday ? 'nifty-1d' : 'nifty-hist',
      margin: { l: 8, r: 52, t: 8, b: 24 },
      xaxis: { showgrid: false, type: isIntraday ? 'category' : undefined, tickfont: { size: 10, color: '#8E8E93' }, nticks: 5 },
      yaxis: { showgrid: true, gridcolor: GRID_COLOR, side: 'right', range: [minY - pad, maxY + pad], tickfont: { size: 10, color: '#8E8E93' } },
      shapes: [
        {
          type: 'line',
          xref: 'paper',
          x0: 0,
          x1: 1,
          yref: 'y',
          y0: lastClose,
          y1: lastClose,
          line: { color: lineColor, width: 1.1, dash: 'dot' },
        },
      ],
      hovermode: 'x unified',
      hoverlabel: HOVER_LABEL,
      showlegend: false,
    };

    Plotly.react(el, [trace], layout, { ...PLOTLY_CONFIG, displayModeBar: false });
  }

  function renderStockPrice(elId, history, mode = 'candle', symbolLabel = 'Price') {
    const el = document.getElementById(elId);
    if (!el || !history || !history.length) return;

    const dates = history.map(d => d.date);
    const opens = history.map(d => d.open);
    const highs = history.map(d => d.high);
    const lows = history.map(d => d.low);
    const closes = history.map(d => d.close);
    const volumes = history.map(d => d.volume || 0);
    const volColors = history.map(d => (d.close >= d.open ? 'rgba(48, 209, 88, 0.42)' : 'rgba(255, 69, 58, 0.42)'));

    const priceTrace =
      mode === 'line'
        ? {
            x: dates,
            y: closes,
            type: 'scatter',
            mode: 'lines',
            name: symbolLabel,
            line: { color: '#0A84FF', width: 2.3 },
            fill: 'tozeroy',
            fillcolor: 'rgba(10, 132, 255, 0.12)',
            yaxis: 'y',
            hovertemplate: '<b>%{x}</b><br>₹%{y:,.2f}<extra></extra>',
          }
        : {
            x: dates,
            open: opens,
            high: highs,
            low: lows,
            close: closes,
            type: 'candlestick',
            name: symbolLabel,
            increasing: { line: { color: '#30D158', width: 1.3 }, fillcolor: '#30D158' },
            decreasing: { line: { color: '#FF453A', width: 1.3 }, fillcolor: '#FF453A' },
            yaxis: 'y',
          };

    const volTrace = {
      x: dates,
      y: volumes,
      type: 'bar',
      name: 'Volume',
      marker: { color: volColors },
      yaxis: 'y2',
      hovertemplate: 'Vol: %{y:,.0f}<extra></extra>',
    };

    const lastClose = closes[closes.length - 1];
    const firstOpen = opens[0] || closes[0];
    const liveColor = lastClose >= firstOpen ? '#30D158' : '#FF453A';
    const isCategoryX = String(dates[0] || '').includes(':');

    const layout = {
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)',
      font: BASE_FONT,
      uirevision: `${symbolLabel}-${mode}-${isCategoryX ? 'intraday' : 'daily'}`,
      margin: { l: 12, r: 58, t: 12, b: 28 },
      xaxis: {
        type: isCategoryX ? 'category' : undefined,
        rangeslider: { visible: false },
        showgrid: true,
        gridcolor: GRID_COLOR,
        nticks: 7,
      },
      yaxis: {
        domain: [0.26, 1.0],
        side: 'right',
        showgrid: true,
        gridcolor: GRID_COLOR,
        tickprefix: '₹',
      },
      yaxis2: {
        domain: [0.0, 0.20],
        side: 'right',
        showgrid: false,
        nticks: 2,
      },
      shapes: [
        {
          type: 'line',
          xref: 'paper',
          x0: 0,
          x1: 1,
          yref: 'y',
          y0: lastClose,
          y1: lastClose,
          line: { color: liveColor, width: 1.2, dash: 'dot' },
        },
      ],
      hovermode: 'x unified',
      hoverlabel: HOVER_LABEL,
      showlegend: false,
    };

    Plotly.react(el, [priceTrace, volTrace], layout, PLOTLY_CONFIG);
  }

  function renderRatioTrend(elId, years, values, label, color = '#0A84FF', suffix = '') {
    const el = document.getElementById(elId);
    if (!el) return;

    const pts = [];
    (years || []).forEach((yr, idx) => {
      const v = values && values[idx];
      if (v !== null && v !== undefined && !Number.isNaN(Number(v))) {
        pts.push({ yr, val: Number(v) });
      }
    });

    if (!pts.length) {
      el.innerHTML = '<div class="h-full flex items-center justify-center text-label-sm text-on-surface-variant">Historical series not reported</div>';
      return;
    }

    const trace = {
      x: pts.map(p => p.yr),
      y: pts.map(p => p.val),
      type: 'scatter',
      mode: 'lines+markers+text',
      line: { color, width: 2.5, shape: 'spline' },
      marker: { color, size: 7, line: { color: '#07090D', width: 1.5 } },
      text: pts.map(p => `${p.val}${suffix}`),
      textposition: 'top center',
      textfont: { size: 10, color: '#F5F5F7' },
      hovertemplate: `<b>%{x}</b><br>${label}: %{y}${suffix}<extra></extra>`,
    };

    const ys = pts.map(p => p.val);
    const pad = (Math.max(...ys) - Math.min(...ys)) * 0.25 || 2;

    const layout = {
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)',
      font: BASE_FONT,
      margin: { l: 16, r: 44, t: 22, b: 28 },
      xaxis: { showgrid: false },
      yaxis: { showgrid: true, gridcolor: GRID_COLOR, side: 'right', range: [Math.min(...ys) - pad, Math.max(...ys) + pad * 1.4], ticksuffix: suffix },
      hoverlabel: HOVER_LABEL,
      showlegend: false,
    };

    Plotly.react(el, [trace], layout, { ...PLOTLY_CONFIG, displayModeBar: false });
  }

  function renderPeersRelative(elId, seriesList) {
    const el = document.getElementById(elId);
    if (!el || !seriesList || !seriesList.length) return;

    const palette = ['#0A84FF', '#30D158', '#5E5CE6', '#FFD60A', '#FF453A'];
    const traces = seriesList.map((s, i) => ({
      x: s.dates,
      y: s.rel_pct,
      type: 'scatter',
      mode: 'lines',
      name: s.code,
      line: { color: palette[i % palette.length], width: i === 0 ? 2.6 : 1.8 },
      hovertemplate: `<b>${s.code}</b>: %{y:+.2f}%<extra></extra>`,
    }));

    const layout = {
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)',
      font: BASE_FONT,
      margin: { l: 14, r: 48, t: 24, b: 28 },
      xaxis: { showgrid: true, gridcolor: GRID_COLOR, nticks: 6 },
      yaxis: { showgrid: true, gridcolor: GRID_COLOR, side: 'right', ticksuffix: '%', zeroline: true, zerolinecolor: 'rgba(255,255,255,0.18)' },
      hovermode: 'x unified',
      hoverlabel: HOVER_LABEL,
      legend: { orientation: 'h', y: 1.12, x: 0, font: { color: '#F5F5F7', size: 11 } },
    };

    Plotly.react(el, traces, layout, PLOTLY_CONFIG);
  }

  function renderPortfolioVsNifty(elId, perfChart) {
    const el = document.getElementById(elId);
    if (!el || !perfChart || !perfChart.dates || !perfChart.dates.length) return;

    const tPort = {
      x: perfChart.dates,
      y: perfChart.portfolio_pct,
      type: 'scatter',
      mode: 'lines',
      name: 'Your Portfolio',
      line: { color: '#0A84FF', width: 2.6 },
      fill: 'tozeroy',
      fillcolor: 'rgba(10, 132, 255, 0.12)',
      hovertemplate: 'Portfolio: %{y:+.2f}%<extra></extra>',
    };

    const tNifty = {
      x: perfChart.dates,
      y: perfChart.nifty_pct,
      type: 'scatter',
      mode: 'lines',
      name: 'NIFTY 50',
      line: { color: '#8E8E93', width: 1.9, dash: 'dot' },
      hovertemplate: 'NIFTY 50: %{y:+.2f}%<extra></extra>',
    };

    const layout = {
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)',
      font: BASE_FONT,
      margin: { l: 12, r: 48, t: 24, b: 28 },
      xaxis: { showgrid: true, gridcolor: GRID_COLOR, nticks: 6 },
      yaxis: { showgrid: true, gridcolor: GRID_COLOR, side: 'right', ticksuffix: '%', zeroline: true, zerolinecolor: 'rgba(255,255,255,0.15)' },
      hovermode: 'x unified',
      hoverlabel: HOVER_LABEL,
      legend: { orientation: 'h', y: 1.14, x: 0, font: { color: '#F5F5F7', size: 11 } },
    };

    Plotly.react(el, [tPort, tNifty], layout, { ...PLOTLY_CONFIG, displayModeBar: false });
  }

  function renderSectorDonut(elId, sectorAlloc) {
    const el = document.getElementById(elId);
    if (!el || !sectorAlloc || !sectorAlloc.length) return;

    const colors = ['#0A84FF', '#30D158', '#5E5CE6', '#FF9F0A', '#FF453A', '#64D2FF'];
    const trace = {
      labels: sectorAlloc.map(s => s.sector),
      values: sectorAlloc.map(s => s.weight_pct),
      type: 'pie',
      hole: 0.64,
      marker: { colors, line: { color: '#07090D', width: 2 } },
      textinfo: 'percent',
      textfont: { color: '#F5F5F7', size: 11 },
      hovertemplate: '<b>%{label}</b><br>%{value:.1f}%<extra></extra>',
    };

    const layout = {
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)',
      font: BASE_FONT,
      margin: { l: 8, r: 8, t: 8, b: 8 },
      hoverlabel: HOVER_LABEL,
      showlegend: true,
      legend: { orientation: 'h', y: -0.12, x: 0.5, xanchor: 'center', font: { color: '#8E8E93', size: 10 } },
    };

    Plotly.react(el, [trace], layout, { ...PLOTLY_CONFIG, displayModeBar: false });
  }

  /**
   * Mutates or appends the latest bar in a history array from a live tick
   * so Candlestick & Line charts reflect live market-hour price fluctuations in place.
   */
  function applyLiveTick(history, tick, tf = '1y') {
    if (!Array.isArray(history) || !history.length || !tick || tick.price == null) return history;
    const last = history[history.length - 1];
    const p = Number(tick.price);

    if (tf === '1d') {
      const hm = tick.minute_hm || (tick.latest_1m_candle && tick.latest_1m_candle.date);
      if (hm && last.date && String(last.date).length === 5 && hm > last.date) {
        history.push({
          date: hm,
          open: Number(last.close || p),
          high: Math.max(Number(last.close || p), p),
          low: Math.min(Number(last.close || p), p),
          close: p,
          volume: (tick.latest_1m_candle && Number(tick.latest_1m_candle.volume)) || 0,
        });
      } else {
        last.close = p;
        last.high = Math.max(Number(last.high || p), p);
        last.low = Math.min(Number(last.low || p), p);
      }
    } else if (tf === '1w') {
      last.close = p;
      last.high = Math.max(Number(last.high || p), p);
      last.low = Math.min(Number(last.low || p), p);
    } else if (last.date === tick.date) {
      last.open = Number(tick.day_open || last.open || p);
      last.high = Math.max(Number(last.high || p), Number(tick.day_high || p), p);
      last.low = Math.min(Number(last.low || p), Number(tick.day_low || p), p);
      last.close = p;
      if (tick.volume) last.volume = Math.max(Number(last.volume || 0), Number(tick.volume));
    } else if (tick.date && last.date < tick.date) {
      history.push({
        date: tick.date,
        open: Number(tick.day_open || p),
        high: Math.max(Number(tick.day_high || p), p),
        low: Math.min(Number(tick.day_low || p), p),
        close: p,
        volume: Number(tick.volume || 0),
      });
    }
    return history;
  }

  return {
    renderNiftyArea,
    renderStockPrice,
    renderRatioTrend,
    renderPeersRelative,
    renderPortfolioVsNifty,
    renderSectorDonut,
    applyLiveTick,
  };
})();
