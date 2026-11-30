(() => {
  "use strict";
  const data = JSON.parse(document.getElementById("demo-data").textContent);
  const cfg = data.configs;
  const hot = data.hot;
  const appids = data.appids;
  const tooltips = data.tooltips;
  const capacities = [8, 16, 32, 64, 128, 256];
  const TOTAL_TOKENS = data.meta.totalInputTokens; // 48,000,000

  const $ = s => document.querySelector(s);
  const $$ = s => [...document.querySelectorAll(s)];
  const number = new Intl.NumberFormat("zh-CN");
  const fmt = v => number.format(v);
  const pct = v => (100 * v).toFixed(1) + "%";
  const fmtSignedPP = v => (v > 0 ? "+" : "") + v.toFixed(1) + " pp";

  const precisionBytes = { fp16: 2, fp8: 1, int8: 1, int4: 0.5 };
  const layout = { kind: "synthetic-gqa", layers: 32, kvHeads: 8, headDim: 128, blockTokens: 64 };
  function bytesPerToken(p = state.precision) {
    return 2 * layout.layers * layout.kvHeads * layout.headDim * precisionBytes[p];
  }
  function tokenCapacity(gb = state.capacity, p = state.precision) {
    return Math.floor((gb * 1e9) / (bytesPerToken(p) * layout.blockTokens)) * layout.blockTokens;
  }
  function tokensToGB(tokens, p = state.precision) {
    return (tokens * bytesPerToken(p)) / 1e9;
  }
  function fmtGB(gb) {
    return gb >= 1 ? gb.toFixed(2) + " GB" : (gb * 1000).toFixed(0) + " MB";
  }

  const state = {
    page: "data",
    capacity: 32,
    precision: "fp16",
    sort: "reuse",
    filterAppid: null,
    retentionMode: "auto", // "auto" | "appid" | "ttl"
    retentionCap: 0.5,
    retentionValidation: "online", // "online" | "offline"
    ttl: "120 秒",
    appidRules: {}
  };

  function resetAppidRules() {
    appids.forEach(a => {
      state.appidRules[a.appid] = {
        tier: a.defaultTier,
        duration: a.defaultDuration
      };
    });
  }
  resetAppidRules();

  const sourceCurves = JSON.parse(JSON.stringify({
    eviction: cfg.eviction,
    retentionAuto: cfg.retentionAuto,
    retentionTtl: cfg.retentionTtl
  }));

  const hidden = {
    eviction: new Set(),
    retention_auto: new Set(),
    retention_appid: new Set(),
    retention_ttl: new Set()
  };

  const palette = ["#3468e8", "#078777", "#8b64cd", "#a86b13"];
  const titles = {
    data: ["KV cache 数据分析", "按模型服务 × MA 实例（完整 2 小时数据），查看复用规律、分 APPID 画像与热点前缀链", "KV 数据分析"],
    eviction: ["KV cache 驱逐策略", "比较同一实例、完整 2 小时窗口下不同容量与基础淘汰策略的命中率", "KV 驱逐策略"],
    retention: ["KV cache 驻留策略", "对比自动抗扫描保护、分 APPID 差异化保护（到期降级）与硬 TTL 回收成本", "KV 驻留策略"]
  };

  const svgNS = "http://www.w3.org/2000/svg";
  function element(tag, attrs = {}, text) {
    const e = document.createElementNS(svgNS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function htmlElement(tag, className, text) {
    const e = document.createElement(tag);
    if (className) e.className = className;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  // ---- Interactive Term Hover/Focus Popover ----
  const termPopover = htmlElement("div", "kv-term-popover");
  termPopover.id = "kv-term-popover";
  termPopover.setAttribute("role", "tooltip");
  termPopover.hidden = true;
  document.body.append(termPopover);

  function showTermPopover(trigger) {
    const key = trigger.getAttribute("data-term");
    const info = tooltips[key];
    if (!info) return;
    const dl = document.createElement("dl");
    for (const [label, body] of [["一句话含义", info.meaning], ["怎么算出来的", info.how], ["拿它做什么决策", info.use]]) {
      dl.append(htmlElement("dt", "", label), htmlElement("dd", "", body));
    }
    termPopover.replaceChildren(htmlElement("h4", "", info.title), dl);
    termPopover.hidden = false;
    const rect = trigger.getBoundingClientRect();
    const popW = termPopover.offsetWidth;
    const popH = termPopover.offsetHeight;
    let left = rect.left;
    if (left + popW > window.innerWidth - 12) left = window.innerWidth - popW - 12;
    if (left < 12) left = 12;
    let top = rect.bottom + 8;
    if (top + popH > window.innerHeight - 12) top = Math.max(12, rect.top - popH - 8);
    termPopover.style.left = left + "px";
    termPopover.style.top = top + "px";
  }
  function hideTermPopover() {
    termPopover.hidden = true;
  }
  document.addEventListener("pointerenter", e => {
    const btn = e.target.closest && e.target.closest("#kv-workbench .kv-term");
    if (btn) showTermPopover(btn);
  }, true);
  document.addEventListener("pointerleave", e => {
    const btn = e.target.closest && e.target.closest("#kv-workbench .kv-term");
    if (btn) hideTermPopover();
  }, true);
  document.addEventListener("focusin", e => {
    const btn = e.target.closest && e.target.closest("#kv-workbench .kv-term");
    if (btn) showTermPopover(btn);
  });
  document.addEventListener("focusout", e => {
    const btn = e.target.closest && e.target.closest("#kv-workbench .kv-term");
    if (btn) hideTermPopover();
  });
  document.addEventListener("keydown", e => {
    if (e.key === "Escape") hideTermPopover();
  });

  // ---- Synthetic Fixture Transform for Precision & Per-APPID Retention ----
  // Strictly for UI/UX review; NOT a trace simulator or measured benchmark.
  function rebuildCurves() {
    const shift = Math.log2(2 / precisionBytes[state.precision]);
    for (const key of ["eviction", "retentionAuto", "retentionTtl"]) {
      const original = sourceCurves[key].rows;
      const strategies = [...new Set(original.map(r => r[1]))];
      cfg[key].rows = [];
      for (const s of strategies) {
        const points = original.filter(r => r[1] === s);
        capacities.forEach((gb, i) => {
          const k = i + shift;
          let hit = points[Math.min(k, points.length - 1)][2];
          if (k >= points.length && !["30 秒", "120 秒", "600 秒"].includes(s)) hit = 0.74;
          cfg[key].rows.push([gb, s, hit, Math.round(hit * TOTAL_TOKENS), TOTAL_TOKENS]);
        });
      }
    }
    rebuildAppidRetentionData();
  }

  function computeAppidBreakdownAt(gb) {
    const lruRow = cfg.eviction.rows.find(r => r[0] === gb && r[1] === "LRU");
    const lruOverall = lruRow ? lruRow[2] : 0.54;
    const scale = lruOverall / 0.54;
    const cap = state.retentionCap;
    const valDiscount = state.retentionValidation === "online" ? 0.86 : 1.0;

    // Count how many high-tier and bypass appids are configured
    const highCount = appids.filter(a => state.appidRules[a.appid].tier === "high").length;
    const bypassOneshot = state.appidRules["demo-oneshot-05"].tier === "bypass";
    const crowdPenalty = Math.max(0, highCount - 3) * 0.015;
    const capPressure = cap >= 0.7 ? 0.018 : cap <= 0.3 ? -0.008 : 0;

    const rows = appids.map(a => {
      const rule = state.appidRules[a.appid];
      const baseHit = Math.min(a.idealHitRate, Math.max(0.05, a.baselineHit32 * scale));
      const headroom = Math.max(0, a.idealHitRate - baseHit);
      let delta = 0;
      let peakGB = 0;
      let note = "随普通 LRU 共享剩余空间";

      if (rule.tier === "high") {
        // Better match to appid's reuse P90 yields stronger retention gain
        const durRatio = Math.min(1.0, rule.duration / Math.max(60, a.reuseP90));
        const capBonus = cap <= 0.3 ? 0.55 : cap >= 0.7 ? 0.92 : 0.80;
        const gainFrac = (0.32 + 0.34 * durRatio) * capBonus * valDiscount * (bypassOneshot ? 1.08 : 0.88);
        delta = Math.max(0, headroom * Math.min(0.82, gainFrac) - crowdPenalty);
        peakGB = Math.min(gb * cap / Math.max(1, highCount), Math.max(0.15, tokensToGB(a.workingSetTokens * 120)));
        if (a.oneShotRatio > 0.6) {
          delta = -0.004;
          note = "冷流量占比过高，设为高优先级反而挤占其他租户";
        } else {
          note = durRatio >= 0.9 ? "保护期覆盖 P90 复用间隔，到期降级无硬删损失" : "保护期略短于 P90，延长保护时长仍有提升空间";
        }
      } else if (rule.tier === "bypass") {
        if (a.oneShotRatio > 0.6) {
          delta = -Math.min(baseHit * 0.16, 0.022);
          note = "跳过热区，小幅牺牲自身冷命中以释放大量热缓存空间";
        } else {
          delta = -Math.min(baseHit * 0.55, 0.24);
          note = "警告：该 APPID 复用率高，跳过热区会显著拉低命中率";
        }
      } else {
        // normal tier experiences slight relief if cold traffic is bypassed, or displacement if too many high tiers / large cap
        const relief = bypassOneshot ? headroom * 0.18 * valDiscount : 0;
        const displacement = highCount > 0 ? Math.min(baseHit * 0.12, (0.008 * highCount + Math.max(0, capPressure))) : 0;
        delta = relief - displacement;
        note = delta >= 0 ? "受益于冷流量过滤，普通区竞争缓解" : "受高优先级保护区挤占，命中率小幅回落";
      }

      const candHit = Math.min(a.idealHitRate, Math.max(0, baseHit + delta));
      return {
        appid: a.appid,
        label: a.label,
        share: a.share,
        inputTokens: a.inputTokens,
        tier: rule.tier,
        duration: rule.duration,
        baseHit,
        candHit,
        deltaPP: (candHit - baseHit) * 100,
        peakGB,
        note
      };
    });

    const totalBaseTokens = rows.reduce((acc, r) => acc + r.inputTokens * r.baseHit, 0);
    const totalCandTokens = rows.reduce((acc, r) => acc + r.inputTokens * r.candHit, 0);
    return {
      rows,
      overallBase: totalBaseTokens / TOTAL_TOKENS,
      overallCand: Math.min(0.739, totalCandTokens / TOTAL_TOKENS),
      overallCandTokens: Math.round(Math.min(0.739, totalCandTokens / TOTAL_TOKENS) * TOTAL_TOKENS),
      overallBaseTokens: Math.round(totalBaseTokens)
    };
  }

  function rebuildAppidRetentionData() {
    const label = state.retentionValidation === "online"
      ? "按 APPID 差异化保护（在线 1h→1h 验证）"
      : "按 APPID 差异化保护（离线 2h 上界）";
    const rows = [];
    capacities.forEach(gb => {
      const res = computeAppidBreakdownAt(gb);
      rows.push([gb, label, res.overallCand, res.overallCandTokens, TOTAL_TOKENS]);
    });
    capacities.forEach(gb => {
      const lru = cfg.eviction.rows.find(r => r[0] === gb && r[1] === "LRU");
      rows.push([gb, "基线 LRU（统一策略）", lru[2], lru[3], TOTAL_TOKENS]);
    });
    capacities.forEach(gb => {
      rows.push([gb, "无限容量参照", 0.74, 35520000, TOTAL_TOKENS]);
    });
    cfg.retentionAppid = {
      id: "ts-retention-appid",
      title: "按 APPID 差异化保护 × 容量 × 命中率",
      rows,
      seriesName: label
    };
  }

  function getActiveRetentionConfig() {
    if (state.retentionMode === "auto") return { key: "retention_auto", cfgObj: cfg.retentionAuto };
    if (state.retentionMode === "appid") return { key: "retention_appid", cfgObj: cfg.retentionAppid };
    return { key: "retention_ttl", cfgObj: cfg.retentionTtl };
  }

  // ---- Chart Renderer ----
  function drawPlot(container, key, customRows, customTitle, legendKey) {
    if (!container || container.closest("[hidden]")) return;
    const isCurve = key === "eviction" || key.startsWith("retention");
    const isTrend = key === "hot";
    const raw = customRows || cfg[key].rows;
    const titleText = customTitle || (cfg[key] && cfg[key].title) || "";
    const hideSet = hidden[legendKey || key] || new Set();
    const series = isCurve ? [...new Set(raw.map(r => r[1]))] : ["分布"];
    const shown = series.filter(s => !hideSet.has(s));
    const rows = isCurve ? raw : raw.map(r => [r[0], "分布", r[1], r[2], r[3]]);
    const xValues = [...new Set(rows.map(r => r[0]))];
    const width = Math.max(240, container.clientWidth - 14);
    const height = container.clientHeight || 275;
    const margin = { left: 57, right: 24, top: 20, bottom: 52 };
    const pw = width - margin.left - margin.right;
    const ph = height - margin.top - margin.bottom;
    const yMax = isTrend ? Math.max(50, Math.ceil(Math.max(...raw.map(r => r[1])) / 50) * 50) : 1;
    const yPos = v => margin.top + ph * (1 - v / yMax);
    const log = key === "reuse";
    const xMax = isCurve ? 256 : key === "life" ? 7200 : isTrend ? 11 : 3600;
    const xPos = v => {
      const ratio = log ? Math.log(Number(v)) / Math.log(xMax) : isTrend ? xValues.indexOf(v) / 11 : Number(v) / xMax;
      return margin.left + pw * ratio;
    };

    const svg = element("svg", { viewBox: "0 0 " + width + " " + height, role: "img", "aria-label": titleText });
    svg.append(element("title", {}, titleText + "；全部为示意数据。完整数值可通过查看数值按钮打开。"));
    for (let i = 0; i <= 5; i++) {
      const v = (yMax * i) / 5;
      const y = yPos(v);
      svg.append(element("line", { x1: margin.left, y1: y, x2: width - margin.right, y2: y, stroke: "#edf1f6", "stroke-width": 1 }));
      svg.append(element("text", { x: margin.left - 10, y: y + 4, "text-anchor": "end" }, isTrend ? Math.round(v) : Math.round(v * 100) + "%"));
    }
    const xticks = isCurve
      ? (width < 500 ? [0, 64, 128, 256] : [0, 32, 64, 128, 192, 256])
      : log
        ? (width < 500 ? [1, 10, 120, 3600] : [1, 5, 30, 120, 600, 3600])
        : key === "life"
          ? (width < 500 ? [0, 2400, 4800, 7200] : [0, 1200, 2400, 3600, 4800, 6000, 7200])
          : xValues.filter((_, i) => i % (width < 550 ? 3 : 2) === 0 || i === 11);

    for (const v of xticks) {
      const x = xPos(v);
      const label = key === "life" ? String(Number(v) / 60) : String(v);
      svg.append(element("text", { x, y: height - 30, "text-anchor": x > width - 40 ? "end" : x < margin.left + 4 ? "start" : "middle" }, label));
    }
    const xLabel = isCurve ? "KV 净容量（GB）" : log ? "复用间隔（秒，对数刻度）" : key === "life" ? "观测活跃跨度（分钟 · 2 小时窗）" : "北京时间 · 每 10 分钟（完整 2 小时）";
    svg.append(element("text", { x: margin.left + pw / 2, y: height - 8, "text-anchor": "middle", class: "kv-axis-label" }, xLabel));
    svg.append(element("text", { transform: "translate(15 " + (margin.top + ph / 2) + ") rotate(-90)", "text-anchor": "middle", class: "kv-axis-label" }, isTrend ? "复用次数" : isCurve ? "Token 命中率" : "累计占比"));

    if (isCurve) {
      const x = xPos(state.capacity);
      svg.append(element("line", { x1: x, y1: margin.top, x2: x, y2: margin.top + ph, stroke: "#b8c5d9", "stroke-dasharray": "3 4", "stroke-width": 1 }));
    }

    series.forEach((s, index) => {
      if (!shown.includes(s)) return;
      const lineRows = rows.filter(r => r[1] === s);
      const isIdeal = s === "无限容量参照";
      const color = isIdeal ? "#94a0b1" : palette[index % palette.length];
      const points = lineRows.map(r => [xPos(r[0]), yPos(r[2])]);
      const pathData = points.map((p, i) => (i ? "L" : "M") + p[0].toFixed(2) + "," + p[1].toFixed(2)).join(" ");
      const attrs = { d: pathData, fill: "none", stroke: color, "stroke-width": isIdeal ? 1.7 : 2.3, "stroke-linecap": "round", "stroke-linejoin": "round" };
      if (isIdeal) attrs["stroke-dasharray"] = "6 5";
      svg.append(element("path", attrs));
      if (!isIdeal) {
        lineRows.forEach(r => svg.append(element("circle", { cx: xPos(r[0]), cy: yPos(r[2]), r: isCurve && r[0] === state.capacity ? 4.5 : 3, fill: "#fff", stroke: color, "stroke-width": 1.7 })));
      }
    });

    const tooltip = htmlElement("div", "kv-tooltip");
    tooltip.hidden = true;
    container.replaceChildren(svg, tooltip);

    const nearest = clientX => {
      const box = svg.getBoundingClientRect();
      const local = ((clientX - box.left) * width) / box.width;
      return xValues.reduce((a, b) => (Math.abs(xPos(a) - local) <= Math.abs(xPos(b) - local) ? a : b));
    };

    function showTooltip(event) {
      const x = nearest(event.clientX);
      const matches = rows.filter(r => r[0] === x && shown.includes(r[1]));
      tooltip.replaceChildren(htmlElement("h4", "", isCurve ? "容量 " + x + " GB" : isTrend ? x : key === "life" ? "活跃跨度 " + fmt(x) + " 秒（" + (x / 60).toFixed(0) + " 分钟）" : "复用间隔 " + fmt(x) + " 秒"));
      for (const r of matches) {
        const row = htmlElement("div", "kv-tooltip-row");
        row.append(htmlElement("span", "", isCurve ? r[1] : isTrend ? "复用次数" : "累计比例"), htmlElement("b", "", isTrend ? fmt(r[2]) : pct(r[2])));
        tooltip.append(row);
        if (!isTrend) {
          tooltip.append(htmlElement("div", "kv-tip-base", isCurve ? fmt(r[3]) + " / " + fmt(r[4]) + " Token" : fmt(r[3]) + " / " + fmt(r[4]) + (key === "life" ? " 个唯一块" : " 个复用事件")));
        }
      }
      tooltip.hidden = false;
      const bounds = container.getBoundingClientRect();
      tooltip.style.left = Math.min(Math.max(5, event.clientX - bounds.left + 14), Math.max(5, container.clientWidth - tooltip.offsetWidth - 8)) + "px";
      tooltip.style.top = Math.max(5, Math.min(event.clientY - bounds.top + 12, container.clientHeight - tooltip.offsetHeight - 5)) + "px";
    }
    svg.addEventListener("pointermove", showTooltip);
    svg.addEventListener("pointerleave", () => { tooltip.hidden = true; });
    svg.addEventListener("click", event => {
      if (isCurve) {
        state.capacity = Number(nearest(event.clientX));
        syncComparisons();
        renderCharts();
      }
    });
  }

  function drawLegend(targetId, legendKey, rows) {
    const target = $(targetId);
    const series = [...new Set(rows.map(r => r[1]))];
    const hideSet = hidden[legendKey];
    target.replaceChildren();
    series.forEach((name, i) => {
      const button = htmlElement("button", "", name);
      button.type = "button";
      button.setAttribute("aria-pressed", String(!hideSet.has(name)));
      const marker = htmlElement("span", "kv-line-key" + (name === "无限容量参照" ? " dashed" : ""));
      marker.style.setProperty("--series-color", name === "无限容量参照" ? "#94a0b1" : palette[i % palette.length]);
      marker.setAttribute("aria-hidden", "true");
      button.prepend(marker);
      button.addEventListener("click", () => {
        if (hideSet.has(name)) hideSet.delete(name);
        else if (series.filter(s => !hideSet.has(s)).length > 1) hideSet.add(name);
        renderCharts();
      });
      target.append(button);
    });
  }

  function renderCharts() {
    if (state.page === "data") {
      drawPlot($("#chart-reuse"), "reuse");
      drawPlot($("#chart-life"), "life");
    } else if (state.page === "eviction") {
      drawLegend("#legend-eviction", "eviction", cfg.eviction.rows);
      drawPlot($("#chart-eviction"), "eviction", cfg.eviction.rows, cfg.eviction.title, "eviction");
    } else {
      const { key, cfgObj } = getActiveRetentionConfig();
      drawLegend("#legend-retention", key, cfgObj.rows);
      drawPlot($("#chart-retention"), "retention", cfgObj.rows, cfgObj.title, key);
    }
  }

  function metric(label, value, foot, highlight = false) {
    const a = htmlElement("article", "metric" + (highlight ? " hit" : ""));
    a.append(htmlElement("div", "metric-name", label), htmlElement("div", "metric-value num", value), htmlElement("div", "metric-foot", foot));
    return a;
  }

  // ---- Page 1: APPID Profile & Hot Chain Table ----
  function renderAppidProfileTable() {
    const tbody = $("#appid-profile-rows");
    tbody.replaceChildren();
    $("#appid-precision-label").textContent = state.precision.toUpperCase();
    appids.forEach(a => {
      const tr = document.createElement("tr");
      if (state.filterAppid === a.appid) tr.className = "is-active";

      const tdId = document.createElement("td");
      tdId.append(htmlElement("strong", "mono", a.appid), htmlElement("div", "kv-prefix-note", a.label));

      const tdType = document.createElement("td");
      tdType.append(htmlElement("span", "kv-pill " + a.archetypeTone, a.archetype));

      const tdReq = htmlElement("td", "right num", fmt(a.requests) + " (" + (a.share * 100).toFixed(0) + "%)");
      const tdHit = htmlElement("td", "right num", pct(a.idealHitRate));
      const wsGB = tokensToGB(a.workingSetTokens * 100);
      const tdHot = htmlElement("td", "right num", a.chainCount + " 条 / " + fmtGB(wsGB));
      const tdReuse = htmlElement("td", "right num", a.reuseP50 + "s / " + a.reuseP90 + "s");
      const tdSpan = htmlElement("td", "right num", a.spanP90Min + " 分钟");
      const tdOne = htmlElement("td", "right num", pct(a.oneShotRatio));

      const tdAct = document.createElement("td");
      const btn = htmlElement("button", "kv-link", state.filterAppid === a.appid ? "已筛选 ✓" : "查看热点链");
      btn.type = "button";
      btn.onclick = () => {
        state.filterAppid = state.filterAppid === a.appid ? null : a.appid;
        renderAppidProfileTable();
        renderHotTable();
      };
      tdAct.append(btn);

      tr.append(tdId, tdType, tdReq, tdHit, tdHot, tdReuse, tdSpan, tdOne, tdAct);
      tbody.append(tr);
    });
  }

  function renderHotTable() {
    const filtered = state.filterAppid ? hot.filter(h => h.appid === state.filterAppid) : hot;
    const sorted = [...filtered].sort((a, b) => b[state.sort] - a[state.sort]);

    const chipWrap = $("#hot-filter-chip-wrap");
    chipWrap.replaceChildren();
    if (state.filterAppid) {
      const chip = htmlElement("span", "kv-filter-chip", "已筛选 APPID：" + state.filterAppid);
      const clear = htmlElement("button", "", "×");
      clear.type = "button";
      clear.setAttribute("aria-label", "清除 APPID 筛选");
      clear.onclick = () => {
        state.filterAppid = null;
        renderAppidProfileTable();
        renderHotTable();
      };
      chip.append(clear);
      chipWrap.append(chip);
    }

    $("#hot-rows").replaceChildren();
    sorted.forEach((h, i) => {
      const row = document.createElement("tr");
      const name = document.createElement("td");
      name.append(
        htmlElement("span", "kv-prefix-name", h.name),
        htmlElement("span", "kv-prefix-note", "完整前缀链 · " + h.blocks + " 个连续块 · 贡献 " + fmt(h.creditedTokens) + " Token")
      );
      row.append(
        htmlElement("td", "num", String(i + 1)),
        name,
        htmlElement("td", "mono", h.appid),
        htmlElement("td", "right num", fmt(h.tokens)),
        htmlElement("td", "right num", fmt(h.reuse)),
        htmlElement("td", "right num", h.reuseP90Sec + " 秒")
      );
      const action = document.createElement("td");
      const b = htmlElement("button", "kv-link", "查看详情");
      b.type = "button";
      b.setAttribute("aria-label", "查看热点 " + h.name);
      b.onclick = () => showHot(h);
      action.append(b);
      row.append(action);
      $("#hot-rows").append(row);
    });
    $("#hot-count-note").textContent = state.filterAppid
      ? `当前筛选 ${state.filterAppid}：展示 ${sorted.length} 条热点前缀链 · 贡献按互斥增量块计量`
      : `展示全部 ${sorted.length} 条示例热点前缀链（覆盖 5 个 APPID）· 贡献按互斥增量块计量`;
  }

  // ---- Page 3: Retention Mode Controls & APPID Rule Table ----
  function renderAppidRuleEditor() {
    const tbody = $("#appid-rule-rows");
    tbody.replaceChildren();
    const tierOptions = [
      ["high", "高优先级保护（到期降级）"],
      ["normal", "普通默认（LRU）"],
      ["bypass", "跳过热区（冷流量过滤）"]
    ];
    const durOptions = [
      [120, "120 秒（2 分钟）"],
      [180, "180 秒（3 分钟）"],
      [300, "300 秒（5 分钟）"],
      [600, "600 秒（10 分钟）"],
      [900, "900 秒（15 分钟）"],
      [1200, "1,200 秒（20 分钟）"]
    ];
    appids.forEach(a => {
      const rule = state.appidRules[a.appid];
      const tr = document.createElement("tr");

      const tdName = document.createElement("td");
      tdName.append(htmlElement("strong", "mono", a.appid), htmlElement("div", "kv-prefix-note", a.label + " · " + a.archetype));

      const tdP90 = htmlElement("td", "right num", a.reuseP90 + " 秒");
      const tdOne = htmlElement("td", "right num", pct(a.oneShotRatio));

      const tdTier = document.createElement("td");
      const selTier = document.createElement("select");
      selTier.setAttribute("aria-label", a.appid + " 保护策略");
      tierOptions.forEach(([val, text]) => {
        const opt = document.createElement("option");
        opt.value = val;
        opt.textContent = text;
        if (rule.tier === val) opt.selected = true;
        selTier.append(opt);
      });
      selTier.onchange = () => {
        state.appidRules[a.appid].tier = selTier.value;
        rebuildAppidRetentionData();
        renderAppidRuleEditor();
        syncComparisons();
        renderCharts();
      };
      tdTier.append(selTier);

      const tdDur = document.createElement("td");
      const selDur = document.createElement("select");
      selDur.setAttribute("aria-label", a.appid + " 保护时长");
      selDur.disabled = rule.tier !== "high";
      durOptions.forEach(([val, text]) => {
        const opt = document.createElement("option");
        opt.value = String(val);
        opt.textContent = text;
        if (rule.duration === val) opt.selected = true;
        selDur.append(opt);
      });
      selDur.onchange = () => {
        state.appidRules[a.appid].duration = Number(selDur.value);
        rebuildAppidRetentionData();
        syncComparisons();
        renderCharts();
      };
      tdDur.append(selDur);

      const tdHint = htmlElement("td", "", a.hint);
      tr.append(tdName, tdP90, tdOne, tdTier, tdDur, tdHint);
      tbody.append(tr);
    });
  }

  function syncRetentionModeUI() {
    const mode = state.retentionMode;
    $$(".kv-mode-tab").forEach(btn => btn.setAttribute("aria-selected", String(btn.dataset.retentionMode === mode)));
    $("#retention-cap-wrap").hidden = mode !== "appid";
    $("#retention-val-wrap").hidden = mode !== "appid";
    $("#retention-appid-editor").hidden = mode !== "appid";
    $("#retention-breakdown-section").hidden = mode !== "appid";
    $("#retention-ttl-wrap").hidden = mode !== "ttl";
    $("#retention-ttl-banner").hidden = mode !== "ttl";

    const badge = $("#retention-mode-badge");
    if (mode === "auto") {
      $("#retention-chart-title").textContent = "自动抗扫描保护 × 容量 × 命中率";
      $("#retention-chart-subtitle").textContent = "无需手工配置秒数：对比 S3-FIFO 前缀保护、频次准入与无保护基线 LRU（完整 2 小时）";
      $("#retention-chart-foot").textContent = "抗扫描机制挡住 42.0% 一次性冷块冲刷，在紧容量区间即可获得正向增益；曲线为示意数据。";
      badge.innerHTML = '<button type="button" class="kv-term" data-term="auto_protect">抗扫描准入 · 完整 2h 公平对照<span class="kv-term-q" aria-hidden="true">?</span></button>';
    } else if (mode === "appid") {
      $("#retention-chart-title").textContent = "按 APPID / 热点链差异化保护 × 容量 × 命中率";
      $("#retention-chart-subtitle").textContent = state.retentionValidation === "online"
        ? "在线可落地验证口径：仅用前 1 小时发现热点链与分位，在后 1 小时独立冷启动验证泛化收益"
        : "离线潜力上界口径：使用完整 2 小时已知热点链作为保护名单，衡量策略理论天花板";
      $("#retention-chart-foot").textContent = "参考 NVIDIA TensorRT-LLM：到期降级回普通优先级不硬删；配额上限防止单租户钉死全实例显存。";
      badge.innerHTML = '<button type="button" class="kv-term" data-term="appid_protect">优先级保护 · 到期降级不硬删<span class="kv-term-q" aria-hidden="true">?</span></button>';
    } else {
      $("#retention-chart-title").textContent = "硬 TTL 回收成本对照（固定 LRU 容量兜底）";
      $("#retention-chart-subtitle").textContent = "同容量、不设 TTL 的 LRU 作为对照；用于估算租约过期或主动释放内存的命中损失";
      $("#retention-chart-foot").textContent = "增加容量不能补回已经因硬 TTL 失效的内容；图中时长为展示样例。";
      badge.innerHTML = '<button type="button" class="kv-term" data-term="hard_ttl">硬 TTL 成本评估 · 访问续期到期清理<span class="kv-term-q" aria-hidden="true">?</span></button>';
    }
  }

  function syncComparisons() {
    $$("[data-budget-note]").forEach(el => {
      el.textContent = `${state.capacity} GB · ${state.precision.toUpperCase()} · 约 ${fmt(tokenCapacity())} Token 可复用预算。示例 GQA 布局；仅 KV 净载荷，不是实例总显存。`;
    });
    $$("[data-precision]").forEach(el => { el.value = state.precision; });
    $$("[data-capacity]").forEach(el => { el.value = String(state.capacity); });
    $("#ttl").value = state.ttl;
    $("#retention-cap").value = String(state.retentionCap);
    $("#retention-validation").value = state.retentionValidation;

    renderAppidProfileTable();

    // Eviction summary
    const p = cfg.eviction.rows.filter(r => r[0] === state.capacity && r[1] !== "无限容量参照");
    const best = p.reduce((a, b) => (a[2] >= b[2] ? a : b));
    $("#policy-summary-title").textContent = "所选容量对照 · " + state.capacity + " GB";
    $("#policy-summary").replaceChildren(...p.map(r => metric(r[1] + " 命中率", pct(r[2]), fmt(r[3]) + " / " + fmt(r[4]) + " Token", r[1] === best[1])));
    $("#policy-insight").textContent = `示例解读：在 ${state.capacity} GB / ${state.precision.toUpperCase()} 下，${best[1]} 命中率为 ${pct(best[2])}，距 2 小时无限容量上限（74.0%）还差 ${((0.74 - best[2]) * 100).toFixed(1)} 个百分点。如需进一步抗冷流量冲刷，可前往「KV 驻留策略」对比 S3-FIFO 与分 APPID 保护。`;

    // Retention summary by mode
    syncRetentionModeUI();
    if (state.retentionMode === "auto") {
      const rows = cfg.retentionAuto.rows.filter(r => r[0] === state.capacity && r[1] !== "无限容量参照");
      const base = rows.find(r => r[1].includes("基线 LRU"));
      const s3 = rows.find(r => r[1].includes("S3-FIFO"));
      const freq = rows.find(r => r[1].includes("频次准入"));
      const gainS3 = (s3[2] - base[2]) * 100;
      const gainFreq = (freq[2] - base[2]) * 100;
      $("#retention-summary-title").textContent = `自动抗扫描保护对照 · ${state.capacity} GB`;
      $("#retention-summary-sub").textContent = "与同容量无保护基线 LRU 对比 · 完整 2 小时分母 48M Token";
      $("#retention-summary").replaceChildren(
        metric("S3-FIFO 前缀保护", pct(s3[2]), `相对基线 LRU ${fmtSignedPP(gainS3)} · ${fmt(s3[3])} Token`, true),
        metric("频次准入（命中≥2次）", pct(freq[2]), `相对基线 LRU ${fmtSignedPP(gainFreq)} · ${fmt(freq[3])} Token`),
        metric("基线 LRU（无保护）", pct(base[2]), `${fmt(base[3])} / ${fmt(base[4])} Token`)
      );
      $("#retention-insight").textContent = `示例解读：因该实例 42.0% 前缀块仅出现 1 次，在 ${state.capacity} GB 预算下启用 S3-FIFO 前缀保护可阻断一次性冷流量冲刷，相对纯 LRU 预计提升 ${fmtSignedPP(gainS3)}，无需手工维护每个租户的 TTL 秒数。`;
    } else if (state.retentionMode === "appid") {
      const res = computeAppidBreakdownAt(state.capacity);
      const delta = (res.overallCand - res.overallBase) * 100;
      const valTag = state.retentionValidation === "online" ? "在线 1h→1h 验证" : "离线 2h 上界";
      $("#retention-summary-title").textContent = `分 APPID 差异化保护对照 · ${state.capacity} GB（${valTag}）`;
      $("#retention-summary-sub").textContent = `保护配额上限 ${Math.round(state.retentionCap * 100)}% · 到期降级回普通优先级`;
      $("#retention-summary").replaceChildren(
        metric("按 APPID 差异化保护", pct(res.overallCand), `${fmt(res.overallCandTokens)} / ${fmt(TOTAL_TOKENS)} Token`, delta >= 0),
        metric("基线 LRU（统一策略）", pct(res.overallBase), `${fmt(res.overallBaseTokens)} / ${fmt(TOTAL_TOKENS)} Token`),
        metric("总体净收益", fmtSignedPP(delta), `${valTag} · 含保护收益与挤占净差`, delta > 0)
      );
      const bestGain = [...res.rows].sort((a, b) => b.deltaPP - a.deltaPP)[0];
      const worstDrop = [...res.rows].sort((a, b) => a.deltaPP - b.deltaPP)[0];
      $("#retention-insight").textContent = `示例解读：在 ${state.capacity} GB（配额上限 ${Math.round(state.retentionCap * 100)}%）下，按 APPID 差异化保护总体变化 ${fmtSignedPP(delta)}。最大受益为 ${bestGain.appid}（${fmtSignedPP(bestGain.deltaPP)}），变化最低为 ${worstDrop.appid}（${fmtSignedPP(worstDrop.deltaPP)}）。请结合下方明细表确认挤占代价在可接受范围内。`;

      const tbody = $("#retention-breakdown-rows");
      tbody.replaceChildren();
      const tierLabel = { high: "高优先级保护", normal: "普通默认", bypass: "跳过热区" };
      res.rows.forEach(r => {
        const tr = document.createElement("tr");
        const cfgText = r.tier === "high" ? `${tierLabel[r.tier]} · ${r.duration}s` : tierLabel[r.tier];
        const deltaCls = r.deltaPP > 0.05 ? "kv-delta-pos" : r.deltaPP < -0.05 ? "kv-delta-neg" : "kv-delta-zero";
        tr.append(
          htmlElement("td", "mono", r.appid),
          htmlElement("td", "", cfgText),
          htmlElement("td", "right num", (r.share * 100).toFixed(0) + "%"),
          htmlElement("td", "right num", pct(r.baseHit)),
          htmlElement("td", "right num", pct(r.candHit)),
          htmlElement("td", "right num " + deltaCls, fmtSignedPP(r.deltaPP)),
          htmlElement("td", "right num", r.peakGB > 0 ? fmtGB(r.peakGB) : "—"),
          htmlElement("td", "", r.note)
        );
        tbody.append(tr);
      });
    } else {
      const t = cfg.retentionTtl.rows.filter(r => r[0] === state.capacity);
      const base = t.find(r => r[1].includes("不设 TTL"));
      const selected = t.find(r => r[1] === state.ttl);
      const delta = (selected[2] - base[2]) * 100;
      $("#retention-summary-title").textContent = `硬 TTL 回收成本对照 · ${state.capacity} GB / ${state.ttl}`;
      $("#retention-summary-sub").textContent = "固定 LRU 驱逐规则 · 评估强制过期带来的命中代价";
      $("#retention-summary").replaceChildren(
        metric("硬 TTL " + state.ttl + " 命中率", pct(selected[2]), fmt(selected[3]) + " / " + fmt(selected[4]) + " Token"),
        metric("同容量 · 不设 TTL", pct(base[2]), "固定 LRU 驱逐规则", true),
        metric("相对不设 TTL 损失", fmtSignedPP(delta), "百分点差值 · 同窗口、同分母")
      );
      $("#retention-insight").textContent = `示例解读：该条件下保留不设 TTL 命中量的 ${pct(selected[2] / base[2])}（变化 ${fmtSignedPP(delta)}）。硬 TTL 用于评估租约过期或主动清理内存的代价，不会比同容量无 TTL LRU 命中更高。`;
    }
  }

  // ---- Modals ----
  function makeTable(headers, rows) {
    const wrap = htmlElement("div", "table-wrap");
    const table = htmlElement("table", "kv-table");
    const head = document.createElement("thead");
    const body = document.createElement("tbody");
    const hr = document.createElement("tr");
    headers.forEach(h => {
      const th = htmlElement("th", "", h);
      th.scope = "col";
      hr.append(th);
    });
    head.append(hr);
    rows.forEach(row => {
      const tr = document.createElement("tr");
      row.forEach(v => tr.append(htmlElement("td", "", String(v))));
      body.append(tr);
    });
    table.append(head, body);
    wrap.append(table);
    return wrap;
  }

  const dialog = $("#modal");
  function modal(title, subtitle, nodes, wide = false) {
    $("#modal-title").textContent = title;
    $("#modal-subtitle").textContent = subtitle;
    $("#modal-body").replaceChildren(...nodes);
    dialog.style.width = wide ? "min(1120px, calc(100vw - 40px))" : "min(820px, calc(100vw - 40px))";
    if (!dialog.open) dialog.showModal();
  }

  function capacityMethod() {
    const intro = htmlElement("p", "kv-dialog-note", "GB 是可复用 KV 数据的净容量预算；1 GB = 1,000,000,000 字节。按单个逻辑实例的一份模型 KV 计算，不等同于单卡或整机显存，也不重复累计多级副本。");
    const current = htmlElement("p", "kv-budget-current", `${state.capacity} GB / ${state.precision.toUpperCase()} → 每 Token ${fmt(bytesPerToken())} 字节，按 64 Token 整块向下取整，可容纳 ${fmt(tokenCapacity())} Token。`);
    const formula = htmlElement("p", "kv-dialog-note", "本 DEMO 采用可核算的 GQA 示例：32 层 × 8 个 KV 头 × 128 维 × K/V 两份 × 每元素字节数。不是现网八模型的实测配置；MLA、混合注意力（Full+Linear）、索引器与 MTP 须使用各自独立 KvLayoutSpec，不套用该公式。");
    const table = makeTable(["KV 精度", "每元素字节", "每 Token 字节", "当前 GB 预算可容纳 Token"], Object.entries(precisionBytes).map(([p, b]) => [p.toUpperCase(), b, fmt(bytesPerToken(p)), fmt(tokenCapacity(state.capacity, p))]));
    const limits = htmlElement("p", "kv-dialog-note", "切换精度保持 GB 预算不变。FP8 与 INT8 在此理想字节模型中容量相同；INT4 按紧密打包估算。未计量化 scale/zero、对齐、元数据、活跃解码 KV、模型权重及运行开销；V5 先聚焦单层逻辑预算，L1(HBM)/L2(DRAM)/L3(SSD) 独立规划页面已纳入 TokenScope V6 演进路线。");
    const source = infoArticle("业界参考", "KVCache.AI 的容量计算区分模型布局和精度；Lab 源码使用 GiB，本站明确采用十进制 GB。", "https://kvcache.ai/tools/kv-cache-hit-rate-simulator/");
    modal("KV 容量与精度口径", "示例布局 · 净载荷估算 · 不是部署配置结论", [intro, current, formula, table, limits, source], true);
  }

  function tableModal(key) {
    const curve = key === "eviction" || key === "retention";
    let c = cfg[key];
    if (key === "retention") c = getActiveRetentionConfig().cfgObj;
    const rows = curve
      ? c.rows.map(r => [r[0] + " GB", r[1], pct(r[2]), fmt(r[3]), fmt(r[4])])
      : c.rows.map(r => [fmt(r[0]), pct(r[1]), fmt(r[2]), fmt(r[3])]);
    modal(c.title + " · 数值", "人工示意数据（完整 2 小时）；比例与分子／分母使用同一份数据", [
      makeTable(curve ? ["容量 / GB", "策略／条件", "命中率", "命中 Token", "输入 Token"] : [key === "reuse" ? "间隔 / 秒" : "跨度 / 秒", "累计比例", "累计数量", "总数"], rows)
    ], curve);
  }

  function showHot(h) {
    const stats = htmlElement("div", "kv-detail-metrics");
    for (const [name, v] of [["完整前缀 Token（合并块）", `${fmt(h.tokens)} (${h.blocks} 块)`], ["2h 复用次数", fmt(h.reuse)], ["来源 APPID / 间隔 P90", `${h.appid} · ${h.reuseP90Sec}s`]]) {
      const cell = document.createElement("div");
      cell.append(htmlElement("small", "", name), htmlElement("strong", "", v));
      stats.append(cell);
    }
    const tabs = htmlElement("div", "kv-detail-tabs");
    const pre = htmlElement("pre", "kv-content", h.excerpt);
    for (const [key, label] of [["excerpt", "完整前缀链内容"], ["json", "原始请求 JSON 节选"]]) {
      const b = htmlElement("button", "btn sm", label);
      b.type = "button";
      b.setAttribute("aria-pressed", String(key === "excerpt"));
      b.onclick = () => {
        [...tabs.children].forEach(x => x.setAttribute("aria-pressed", String(x === b)));
        pre.textContent = key === "excerpt"
          ? h.excerpt
          : JSON.stringify({ model: "demo-model-64k", appid: h.appid, messages: [{ role: "system", content: h.excerpt }], temperature: 0.1 }, null, 2);
      };
      tabs.append(b);
    }
    const chart = htmlElement("div", "kv-plot");
    const heading = htmlElement("h3", "", "完整 2 小时复用次数趋势（每 10 分钟一桶）");
    modal("热点前缀链详情 · " + h.name, "前缀树路径合并（非孤立单块）· 示例来源 " + h.hash, [
      stats, tabs, pre,
      htmlElement("p", "kv-dialog-note", "原文为内容节选；Token 数表示从根到该节点的完整共享前缀链长度，命中贡献按互斥增量块统计。hash_id 是来源请求标识，不是 KV 块列表。"),
      heading, chart
    ], true);
    requestAnimationFrame(() => drawPlot(chart, "hot", cfg.hot.rows.map((r, i) => [r[0], h.trend[i]])));
  }

  function infoArticle(title, text, link) {
    const a = document.createElement("article");
    a.append(htmlElement("h3", "", title), htmlElement("p", "", text));
    if (link) {
      const p = document.createElement("p");
      const anchor = htmlElement("a", "", "查看原始资料 ↗");
      anchor.href = link;
      anchor.target = "_blank";
      anchor.rel = "noopener";
      p.append(anchor);
      a.append(p);
    }
    return a;
  }

  function sources() {
    const list = htmlElement("div", "kv-info-list");
    if (state.page === "data") {
      list.append(
        infoArticle("KVCache Cache in the Wild (USENIX ATC'25)", "复用间隔分布、活跃跨度与不同业务负载差异的分析方法；本页沿用该方法，不套用论文默认阈值。", "https://arxiv.org/html/2506.02634v1"),
        infoArticle("Alibaba Tair Optimizer", "热点前缀树（路径合并）与生命周期分析。TokenScope 通过原始 request_input 关联原文与 JSON。", "https://github.com/alibaba/tair-kvcache/tree/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer"),
        infoArticle("Cache-to-Cache (C2C · ICLR 2026 · 前沿参考)", "跨模型 KV 语义投影与可学习层门控技术。不混入当前无损精确前缀命中仿真，但启发两项长期演进：① 按层组件建模混合注意力 KV 布局；② 未来探索多模型日志中的“跨模型同上下文重复度”。", "https://github.com/thu-nics/C2C")
      );
    } else if (state.page === "eviction") {
      list.append(
        infoArticle("KVCache.AI Lab", "多策略容量—命中曲线、无限容量参照与布局换算。保留完整 2h 冷起点与十进制 GB 口径。", "https://kvcache.ai/tools/kv-cache-hit-rate-simulator/"),
        infoArticle("TokenScope V6 演进参考：DeepSeek DeepInfer / SGLang HiCache / Mooncake", "V5 后端已预留 L1(HBM)/L2(DRAM)/L3(SSD) 多级容量预算与层级搬运字节统计，独立分级规划页面将于 TokenScope V6 推出。", "https://github.com/deepseek-ai/DeepInfer/blob/main/doc/inference_deployment_qa.md")
      );
    } else {
      list.append(
        infoArticle("NVIDIA TensorRT-LLM Retention Policy（模式 ② 原型）", "按输入前缀/租户设置优先级与保护期，到期恢复普通优先级（降级），而非硬 TTL 删除。", "https://nvidia.github.io/TensorRT-LLM/latest/features/kvcache.html"),
        infoArticle("vLLM AIBrix S3-FIFO & SGLang HiCache（模式 ① 原型）", "通过 Small/Main/Ghost 分段队列与频次准入（write_through_selective）挡住一次性冷流量冲刷。", "https://github.com/vllm-project/aibrix/blob/ae040c23ccefe188f51acdff68c38c1c61fedaa8/python/aibrix_kvcache/aibrix_kvcache/l1/eviction_policy/s3fifo.py"),
        infoArticle("DeepSeek DeepInfer 部署 Q&A", "明确区分 Agent 与 Chatbot 等不同业务的缓存保留策略，印证按 APPID 差异化配置的工程必要性。", "https://github.com/deepseek-ai/DeepInfer/blob/main/doc/inference_deployment_qa.md"),
        infoArticle("Alibaba Tair TTL（模式 ③ 辅助对照）", "滑动硬 TTL 到期失效与 LRU 兜底，用作内存回收成本评估。", "https://github.com/alibaba/tair-kvcache/blob/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer/eviction_policy/ttl.cc")
      );
    }
    modal(titles[state.page][2] + " · 业界参考", "权威论文与开源引擎依据（区分当前 V5 能力与前沿/V6 预留）", [list]);
  }

  function scope() {
    const list = htmlElement("div", "kv-info-list");
    list.append(
      infoArticle("输入：完整 2 小时 MA 数据", "读取已完成 MA 监控的完整 2 小时数据（合并 pre + now）或单份 2 小时 MA 文件，不把前半小时/前 1 小时丢弃作预热。"),
      infoArticle("先选代表实例，再做深度分析", "对同规格 24 个 UUID 做轻量流量概览，确定性抽签选定 demo-ma-07。当前无明显离群，不追加异常 UUID。"),
      infoArticle("完整 2 小时序列与在线验证切分", "10:00—12:00 共 7,200 条请求（48M 输入 Token）全部参与冷起点仿真；模式 ② 支持“前 1h 发现 → 后 1h 验证”防止未来信息泄漏。")
    );
    modal("分析范围", "示例运行 kv-demo-20261130-2h", [list]);
  }

  function method() {
    const list = htmlElement("div", "kv-info-list");
    list.append(
      infoArticle("命中率口径", "现场观测 ＝ Σ cached_tokens / Σ prompt_tokens；仿真 ＝ Σ 可复用连续前缀 Token / Σ 模板后输入 Token（完整 2 小时空缓存起点）。"),
      infoArticle("复用间隔与活跃跨度", "复用间隔仅统计已复用事件，一次性冷块单列；活跃跨度为 2h 窗口内首次至末次差值，非物理销毁时间。"),
      infoArticle("热点前缀链与按 APPID 拆解", "热点为前缀树路径合并后的完整共享前缀链（非单个 block），按互斥增量块计贡献；支持按 APPID 查看画像与下钻。"),
      infoArticle("三模式驻留策略", "模式 ① 为自动抗扫描（S3-FIFO/频次准入）；模式 ② 为按 APPID 优先级+保护期（到期降级+配额上限+挤占明细）；模式 ③ 为硬 TTL 回收成本对照。"),
      infoArticle("DEMO 边界", "全部数字、曲线、实例标识与原文均为人工示意，仅用于产品设计与交互评审，不是真实仿真跑分。")
    );
    modal("指标口径与设计说明", "TokenScope V5 R2 · KV 同事工作台", [list]);
  }

  function openResults() {
    const note = htmlElement("p", "kv-dialog-note", "沿用已验收前端“打开运行”的选择方式；此处仅提供独立 DEMO 的完整 2 小时示例结果。");
    const item = htmlElement("button", "kv-readonly");
    item.type = "button";
    item.append(
      htmlElement("b", "", "示例模型服务 · GQA / 64K × demo-ma-07"),
      htmlElement("span", "", "kv-demo-20261130-2h · 2026/11/24 10:00—12:00（完整 2 小时）· 已完成"),
      htmlElement("span", "", "7,200 条请求 · 5 个 APPID · 无预热 · 无异常 UUID 追加")
    );
    item.onclick = () => {
      dialog.close();
      notify("已打开完整 2 小时示例结果，三个页面共享该实例与时间窗。");
    };
    modal("打开分析结果", "读取已有成果", [note, item]);
  }

  let toastTimer;
  function notify(text) {
    clearTimeout(toastTimer);
    $("#toast").textContent = text;
    $("#toast").hidden = false;
    toastTimer = setTimeout(() => { $("#toast").hidden = true; }, 4500);
  }

  function exportExample() {
    const snapshot = {
      demo_only: true,
      version: "V5-R2-20261130",
      page: state.page,
      window: data.meta.window,
      window_hours: 2,
      capacity_gb: state.capacity,
      precision: state.precision,
      bytes_per_token: bytesPerToken(),
      block_tokens: layout.blockTokens,
      estimated_token_capacity: tokenCapacity(),
      capacity_scope: "single_logical_instance_reusable_kv_payload",
      retention_mode: state.retentionMode,
      retention_cap: state.retentionCap,
      retention_validation: state.retentionValidation,
      appid_rules: state.appidRules,
      hard_ttl: state.ttl
    };
    const blob = new Blob([JSON.stringify(snapshot, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "TokenScope_V5_R2_KV_" + state.page + "_example.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    notify("已下载当前页面示意 JSON 快照（不含真实生产数据）。");
  }

  // ---- Routing & Event Bindings ----
  function route() {
    hideTermPopover();
    if (!location.hash.startsWith("#/kv/")) {
      $("#kv-workbench").hidden = true;
      return;
    }
    $("#kv-workbench").hidden = false;
    $("#users-page").hidden = true;
    $("#ranking-page").hidden = true;
    $(".crumb span").textContent = "同事工作台";
    $$(".nav-item").forEach(a => a.removeAttribute("aria-current"));

    const hash = location.hash;
    state.page = hash === "#/kv/eviction" ? "eviction" : hash === "#/kv/retention" ? "retention" : "data";
    const [title, desc, crumb] = titles[state.page];
    $("#page-title").textContent = title;
    $("#page-description").textContent = desc;
    $(".crumb strong").textContent = crumb;
    document.title = crumb + " · TokenScope V5 R2 DEMO";
    $$(".kv-page").forEach(s => { s.hidden = s.id !== "page-" + state.page; });
    $$(`a[href="#/kv/${state.page}"]`).forEach(a => a.setAttribute("aria-current", "page"));
    syncComparisons();
    requestAnimationFrame(renderCharts);
  }

  $$("a[href^='#/kv/']").forEach(a => {
    a.onclick = e => {
      e.preventDefault();
      location.hash = a.getAttribute("href");
      route();
    };
  });
  $$("[data-precision]").forEach(select => {
    select.onchange = () => {
      state.precision = select.value;
      rebuildCurves();
      syncComparisons();
      renderCharts();
    };
  });
  $$("[data-capacity]").forEach(select => {
    select.onchange = () => {
      state.capacity = Number(select.value);
      syncComparisons();
      renderCharts();
    };
  });
  $$(".kv-mode-tab").forEach(btn => {
    btn.onclick = () => {
      state.retentionMode = btn.dataset.retentionMode;
      syncComparisons();
      renderCharts();
    };
  });
  $("#retention-cap").onchange = e => {
    state.retentionCap = Number(e.target.value);
    rebuildAppidRetentionData();
    syncComparisons();
    renderCharts();
  };
  $("#retention-validation").onchange = e => {
    state.retentionValidation = e.target.value;
    rebuildAppidRetentionData();
    syncComparisons();
    renderCharts();
  };
  $("#reset-appid-rules").onclick = () => {
    resetAppidRules();
    rebuildAppidRetentionData();
    renderAppidRuleEditor();
    syncComparisons();
    renderCharts();
    notify("已恢复基于各 APPID 复用间隔 P90 与冷块占比的推荐保护配置。");
  };
  $("#ttl").onchange = e => {
    state.ttl = e.target.value;
    syncComparisons();
    renderCharts();
  };
  $("#hot-sort").onchange = e => {
    state.sort = e.target.value;
    renderHotTable();
  };
  $("#goto-appid-retention").onclick = () => {
    state.retentionMode = "appid";
    location.hash = "#/kv/retention";
    route();
  };
  $$("[data-table]").forEach(b => { b.onclick = () => tableModal(b.dataset.table); });
  $("#retention-table-btn").onclick = () => tableModal("retention");
  $("#capacity-method-button").onclick = capacityMethod;
  $("#scope-button").onclick = scope;
  $("#sources-button").onclick = sources;
  $("#method-button").onclick = method;
  $("#results-button").onclick = openResults;
  $("#export-button").onclick = exportExample;
  $("#modal-close").onclick = () => dialog.close();
  dialog.addEventListener("click", e => { if (e.target === dialog) dialog.close(); });
  window.addEventListener("hashchange", route);
  window.addEventListener("resize", () => { clearTimeout(window._kvResize); window._kvResize = setTimeout(renderCharts, 100); });

  rebuildCurves();
  renderAppidProfileTable();
  renderHotTable();
  renderAppidRuleEditor();
  route();
})();
