// In-page checks for aiZee web visual verification.
// Adapted from 100x-engineer-skill lib/page-checks.mjs (MIT, (c) 2026 Dead Internet Studios).
// Runs inside the page through page.evaluate, so it must not reference anything outside itself.
// Given { touch, minTap, minFont, deviceWidth }, returns { findings, examined }.
function collectChecks(opts) {
  const touch = opts.touch, minTap = opts.minTap, minFont = opts.minFont, deviceWidth = opts.deviceWidth;
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const findings = [];
  const examined = { elements: 0, interactive: 0, textElements: 0, skipped: 0 };
  const INTERACTIVE =
    'a[href], button, input:not([type="hidden"]), select, textarea, summary, [role="button"], [role="link"], [role="tab"], [role="menuitem"], [role="checkbox"], [role="switch"], [onclick], [tabindex]:not([tabindex="-1"])';
  const esc = (value) => (window.CSS && CSS.escape ? CSS.escape(value) : value);

  const selectorOf = (el) => {
    const parts = [];
    for (let node = el; node && node.nodeType === 1 && parts.length < 4; node = node.parentElement) {
      if (node.id) {
        parts.unshift('#' + esc(node.id));
        break;
      }
      const classes = (node.getAttribute('class') || '').trim().split(/\s+/).filter(Boolean).slice(0, 2);
      parts.unshift(node.tagName.toLowerCase() + classes.map((c) => '.' + esc(c)).join(''));
    }
    return parts.join(' > ');
  };
  const textOf = (el) => (el.innerText || el.getAttribute('aria-label') || el.getAttribute('title') || el.value || '').trim().replace(/\s+/g, ' ').slice(0, 48);
  const skippedCache = new WeakMap();
  const skipped = (el) => {
    if (skippedCache.has(el)) return skippedCache.get(el);
    const parent = el.parentElement;
    const hidden = Boolean(parent) && (skipped(parent) || (parent.tagName === 'DETAILS' && !parent.open && el.tagName !== 'SUMMARY') || getComputedStyle(parent).contentVisibility === 'hidden');
    skippedCache.set(el, hidden);
    return hidden;
  };
  const isVisible = (el) => {
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden' || s.visibility === 'collapse' || Number(s.opacity) === 0 || skipped(el)) return false;
    const r = el.getBoundingClientRect();
    return r.width >= 1 && r.height >= 1;
  };
  const ownText = (el) => Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.nodeValue.trim().length > 0);
  const add = (check, severity, el, detail) => {
    findings.push({ check, severity, sel: el ? selectorOf(el) : '', text: el ? textOf(el) : '', detail });
  };
  const more = (check, severity, extra, what) => {
    if (extra > 0) findings.push({ check, severity, sel: '', text: '', detail: extra + ' more ' + what, count: extra });
  };
  const safe = (name, fn) => {
    try { fn(); } catch (error) {
      findings.push({ check: 'checker', severity: 'info', sel: '', text: '', detail: name + ' check failed to run. ' + error.message });
    }
  };
  const inScrollerCache = new WeakMap();
  const inScroller = (el) => {
    for (let node = el.parentElement; node && node !== document.body && node !== document.documentElement; node = node.parentElement) {
      if (!inScrollerCache.has(node)) {
        const s = getComputedStyle(node);
        inScrollerCache.set(node, /(auto|scroll)/.test(s.overflowX) && node.scrollWidth > node.clientWidth + 1);
      }
      if (inScrollerCache.get(node)) return true;
    }
    return false;
  };

  const ELEMENT_CAP = 4000;
  const allElements = Array.from(document.querySelectorAll('body *'));
  const visible = allElements.slice(0, ELEMENT_CAP).filter(isVisible);
  examined.elements = visible.length;
  examined.skipped = Math.max(0, allElements.length - ELEMENT_CAP);
  if (examined.skipped > 0) findings.push({ check: 'notExamined', severity: 'weak', sel: '', text: '', detail: examined.skipped + ' elements after the first ' + ELEMENT_CAP + ' were not measured, so a clean result covers only the top of the page', count: 1 });
  const meaningful = (el) => ownText(el) || el.matches(INTERACTIVE) || /^(IMG|CANVAS|VIDEO|SVG|INPUT|SELECT|TEXTAREA)$/i.test(el.tagName);

  safe('blank', () => {
    const hasText = (document.body.innerText || '').trim().length > 0;
    if (!hasText && !document.querySelector('canvas, img, video, svg')) {
      findings.push({ check: 'blank', severity: 'broken', sel: 'body', text: '', detail: 'the page renders no text, canvas, image or svg' });
    }
  });

  safe('zoomedOut', () => {
    if (!touch || !deviceWidth || vw <= deviceWidth * 1.02) return;
    findings.push({
      check: 'zoomedOut', severity: 'broken', sel: 'html', text: '',
      detail: 'the layout is ' + vw + 'px wide on a ' + deviceWidth + 'px screen, so the phone shrinks the whole page. Add a width=device-width viewport meta tag and fix whatever is wider than the screen',
    });
  });

  safe('overflowX', () => {
    const width = Math.max(document.documentElement.scrollWidth, document.body ? document.body.scrollWidth : 0);
    if (width > vw + 1) {
      findings.push({ check: 'overflowX', severity: 'broken', sel: 'html', text: '', detail: 'the page is ' + width + 'px wide in a ' + vw + 'px viewport, ' + (width - vw) + 'px too wide' });
    }
  });

  safe('offscreen', () => {
    const hits = [];
    for (const el of visible) {
      if (!meaningful(el) || el.ownerSVGElement) continue;
      if (el.closest('[aria-hidden="true"]') && !el.matches(INTERACTIVE)) continue;
      const s = getComputedStyle(el);
      if (s.pointerEvents === 'none' && !ownText(el)) continue;
      const r = el.getBoundingClientRect();
      const fixed = s.position === 'fixed';
      const cutLeft = r.left < -1 && r.right > 1;
      const cutRight = r.right > vw + 1 && r.left < vw - 1;
      const cutBottom = fixed && r.bottom > vh + 1 && r.top < vh - 1;
      const cutTop = fixed && r.top < -1 && r.bottom > 1;
      if (!(cutLeft || cutRight || cutBottom || cutTop)) continue;
      if (!fixed && inScroller(el)) continue;
      hits.push({ el, over: Math.max(-r.left, r.right - vw, fixed ? r.bottom - vh : 0, fixed ? -r.top : 0) });
    }
    hits.sort((a, b) => b.over - a.over);
    for (const hit of hits.slice(0, 8)) add('offscreen', 'broken', hit.el, 'cut off by ' + Math.round(hit.over) + 'px at the screen edge');
    more('offscreen', 'broken', hits.length - 8, 'elements cut off at the screen edge');
  });

  safe('unreachable', () => {
    let count = 0;
    for (const el of visible) {
      if (!el.matches(INTERACTIVE)) continue;
      const r = el.getBoundingClientRect();
      const outside = r.right <= 0 || r.left >= vw;
      if (!outside || inScroller(el) || getComputedStyle(el).position === 'fixed') continue;
      if (count++ < 6) add('unreachable', 'weak', el, 'interactive element sits fully outside the viewport with no scroller to reach it');
    }
    more('unreachable', 'weak', count - 6, 'interactive elements outside the viewport with no scroller to reach them');
  });

  const visuallyHidden = (el) => {
    const r = el.getBoundingClientRect();
    return r.width <= 2 && r.height <= 2;
  };

  safe('truncated', () => {
    let count = 0;
    let extraImportant = 0;
    for (const el of visible) {
      if (!ownText(el)) continue;
      examined.textElements += 1;
      const s = getComputedStyle(el);
      if (s.display === 'inline' || el.tagName === 'INPUT' || visuallyHidden(el)) continue;
      const xClip = /(hidden|clip)/.test(s.overflowX) && el.scrollWidth > el.clientWidth + 1;
      const yClip = /(hidden|clip)/.test(s.overflowY) && el.scrollHeight > el.clientHeight + 2;
      if (!xClip && !yClip) continue;
      const important = el.matches(INTERACTIVE) || Boolean(el.closest('button, a[href], [role="button"], label, h1, h2, h3, th, [role="tab"]'));
      const how = xClip ? 'cut off horizontally by ' + (el.scrollWidth - el.clientWidth) + 'px' : 'cut off vertically by ' + (el.scrollHeight - el.clientHeight) + 'px';
      if (count++ < 12) add('truncated', important ? 'broken' : 'weak', el, 'text ' + how + (s.textOverflow === 'ellipsis' ? ' with an ellipsis' : ''));
      else if (important) extraImportant += 1;
    }
    more('truncated', extraImportant > 0 ? 'broken' : 'weak', count - 12, 'elements with text cut off');
  });

  safe('tapTargets', () => {
    if (!touch) return;
    let count = 0;
    for (const el of visible) {
      if (!el.matches(INTERACTIVE)) continue;
      examined.interactive += 1;
      const r = el.getBoundingClientRect();
      if (r.width >= minTap || r.height >= minTap) continue;
      if (r.width < 8 || r.height < 8) continue;
      if (el.closest('label')) continue;
      if (count++ < 8) add('tapTargets', 'weak', el, 'tap target ' + Math.round(r.width) + 'x' + Math.round(r.height) + 'px, under the ' + minTap + 'px a finger can hit');
    }
    more('tapTargets', 'weak', count - 8, 'tap targets under ' + minTap + 'px');
  });

  safe('tinyText', () => {
    let count = 0;
    for (const el of visible) {
      if (!ownText(el) || visuallyHidden(el)) continue;
      const size = parseFloat(getComputedStyle(el).fontSize);
      if (!(size > 0 && size < minFont)) continue;
      if (count++ < 6) add('tinyText', 'weak', el, 'text at ' + size + 'px, under the ' + minFont + 'px that stays readable');
    }
    more('tinyText', 'weak', count - 6, 'elements with text under ' + minFont + 'px');
  });

  safe('overlap', () => {
    const interactive = visible.filter((el) => el.matches(INTERACTIVE));
    let count = 0;
    for (const el of interactive.slice(0, 300)) {
      const r = el.getBoundingClientRect();
      if (r.width < 4 || r.height < 4) continue;
      const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      if (cx < 0 || cy < 0 || cx > vw || cy > vh) continue;
      const top = document.elementFromPoint(cx, cy);
      if (!top || el.contains(top) || top.contains(el)) continue;
      if (count++ < 6) add('overlap', 'broken', el, 'another element covers its center, so it cannot be tapped or read');
    }
    more('overlap', 'broken', count - 6, 'interactive elements covered at their center');
  });

  safe('images', () => {
    for (const img of Array.from(document.querySelectorAll('img')).slice(0, 60)) {
      if (!isVisible(img)) continue;
      if (img.complete && img.naturalWidth === 0) add('images', 'broken', img, 'image failed to load');
    }
  });

  safe('viewportMeta', () => {
    if (!touch) return;
    const meta = document.querySelector('meta[name="viewport"]');
    if (!meta || !/width\s*=\s*device-width/.test(meta.getAttribute('content') || '')) {
      findings.push({ check: 'viewportMeta', severity: 'weak', sel: 'head', text: '', detail: 'no width=device-width viewport meta tag, so phones pick their own layout width' });
    }
  });

  return { findings, examined };
}
