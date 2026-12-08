/* Trang truy xuất chỉ hiển thị dữ liệu từ backend; không có công thức nghiệp vụ. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id), root = '/api/production/trace/';
  const node = (tag, text, cls) => { const n = document.createElement(tag); if (text !== undefined && text !== null) n.textContent = text; if (cls) n.className = cls; return n; };
  const num = v => v === null || v === undefined || v === '' || Number.isNaN(Number(v)) ? '—' : new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 }).format(Number(v));
  const txt = v => v === null || v === undefined || v === '' ? '—' : String(v);
  const arr = v => Array.isArray(v) ? v : [];
  const dateText = v => { if (!v) return '—'; const d = new Date(v); return Number.isNaN(d.getTime()) ? String(v) : (/^\d{4}-\d{2}-\d{2}$/.test(String(v)) ? new Intl.DateTimeFormat('vi-VN', { timeZone: 'UTC' }).format(d) : new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }).format(d)); };
  let ticket = 0, mode = 'backward';

  function message(text, error = false) { $('message').textContent = text; $('message').dataset.error = String(error); }
  function setBusy(busy) { for (const id of ['goBackward', 'goForward']) $(id).disabled = busy; }

  async function api(path) {
    const response = await fetch(root + path, { cache: 'no-store' });
    if (response.status === 401) { location.assign('/login?next=' + encodeURIComponent(location.pathname)); throw Error('Phiên đăng nhập đã hết.'); }
    let data = null; try { data = await response.json(); } catch { /* phản hồi không phải JSON */ }
    if (!response.ok) {
      const d = data?.detail;
      const detail = typeof d === 'string' ? d : Array.isArray(d) ? d.map(x => x.msg).filter(Boolean).join('\n') : d?.message;
      throw Error(detail || (response.status === 404 ? 'Không tìm thấy mã đã nhập.' : response.status === 403 ? 'Bạn không có quyền xem truy xuất.' : 'Không tra cứu được (HTTP ' + response.status + ').'));
    }
    return data || {};
  }

  function pill(text, cls) { return node('span', text, 'pill' + (cls ? ' ' + cls : '')); }
  function iqcPill(iqc) { const r = iqc?.result; if (!r) return pill('Chưa kiểm', ''); const up = String(r).toUpperCase(); return pill('IQC ' + up, up === 'OK' ? 'ok' : up === 'NG' ? 'ng' : ''); }
  function link(text, href) { const a = node('a', text); a.href = href; return a; }
  function handoverCell(id, state) { const td = node('td'); if (id) td.append(link(String(id), '/production/handovers?document_id=' + encodeURIComponent(id))); else td.textContent = '—'; if (state) td.append(node('small', state)); return td; }
  function chips(diaries) {
    const box = node('div', undefined, 'chips'), list = arr(diaries);
    if (!list.length) { box.append(node('span', 'Không có nhật ký', 'hint')); return box; }
    for (const d of list) { const c = node('span', txt(d?.code || d?.id), 'chip'); const extra = [d?.date && dateText(d.date), d?.machine_id].filter(Boolean).join(' · '); if (extra) c.append(node('small', extra)); box.append(c); }
    return box;
  }
  function table(headers, rows) {
    const wrap = node('div', undefined, 'trace-table scroll'), t = node('table'), head = node('tr');
    for (const h of headers) head.append(node('th', h)); t.append(head);
    for (const r of rows) t.append(r); wrap.append(t); return wrap;
  }
  function meta(pairs) { const m = node('p', undefined, 'trace-meta'); for (const [k, v] of pairs) { const s = node('span', k + ': '); s.append(node('b', txt(v))); m.append(s); } return m; }
  function empty(text) { return node('div', text, 'trace-empty'); }

  function renderBackward(data) {
    const host = $('result'); host.replaceChildren();
    const runs = arr(data.runs);
    if (!runs.length) { host.append(empty('Không có lệnh sản xuất nào khớp mã này.')); return; }
    for (const run of runs) {
      const card = node('article', undefined, 'trace-card');
      card.append(node('h2', 'LSX ' + txt(run.official_code || run.run_id)));
      card.append(meta([['Trạng thái', run.status], ['Máy', run.machine_id], ['CTĐH', arr(run.order_line_ids).join(', ') || null]]));
      const links = node('div', undefined, 'trace-links'); const q = run.official_code || run.run_id; if (q) links.append(link('Mở danh sách nhật ký', '/production/runs?q=' + encodeURIComponent(q))); card.append(links);
      card.append(node('h3', 'Nhật ký'), chips(run.diaries));
      card.append(node('h3', 'Lô nguyên vật liệu đã dùng'));
      const lots = arr(run.lots);
      if (!lots.length) { card.append(empty('Chưa có lô NVL nào được cấp cho lệnh này.')); host.append(card); continue; }
      const rows = lots.map(l => {
        const tr = node('tr'), lotTd = node('td'); lotTd.append(node('strong', txt(l.receipt_id)));
        if (l.receipt_id) { lotTd.append(node('br')); lotTd.append(link('Truy xuôi lô này', '#lot=' + encodeURIComponent(l.receipt_id))); lotTd.lastChild.onclick = e => { e.preventDefault(); $('lot').value = l.receipt_id; select('forward'); search(); }; }
        const iq = node('td'); iq.append(iqcPill(l.iqc));
        tr.append(lotTd, node('td', txt(l.lot_label || [dateText(l.produced_date), l.spec].filter(x => x && x !== '—').join(' · ') || null)), node('td', txt(l.supplier)), iq, node('td', num(l.issued_kg), 'num'), handoverCell(l.handover_id, l.handover_state));
        return tr;
      });
      card.append(table(['Mã nhập', 'Lô (ngày SX · quy cách)', 'Nhà cung cấp', 'IQC', 'Đã cấp (kg)', 'Biên bản bàn giao'], rows));
      host.append(card);
    }
  }

  function renderForward(data) {
    const host = $('result'); host.replaceChildren();
    const lot = data.lot;
    if (!lot) { host.append(empty('Không có thông tin lô.')); return; }
    const card = node('article', undefined, 'trace-card');
    card.append(node('h2', 'Lô ' + txt(lot.receipt_id)));
    card.append(meta([['Lô', lot.lot_label], ['Nhà cung cấp', lot.supplier], ['Đã nhập (kg)', num(lot.received_kg)], ['Tồn (kg)', num(lot.stock_kg)]]));
    const iq = node('p', undefined, 'trace-meta'); iq.append(iqcPill(lot.iqc)); card.append(iq);
    card.append(node('h3', 'Các lần cấp ra sản xuất'));
    const issues = arr(data.issues);
    if (!issues.length) card.append(empty('Lô này chưa được cấp cho lệnh sản xuất nào.'));
    else card.append(table(['Phiếu cấp', 'Đã cấp (kg)', 'LSX', 'Trạng thái', 'Nhật ký', 'Biên bản bàn giao'], issues.map(i => {
      const tr = node('tr'), runTd = node('td'), diaryTd = node('td'), run = i.run || {};
      const code = run.official_code || run.run_id;
      if (code) runTd.append(link(String(code), '/production/runs?q=' + encodeURIComponent(code))); else runTd.textContent = '—';
      diaryTd.append(chips(i.diaries));
      tr.append(node('td', txt(i.issue_id)), node('td', num(i.kg), 'num'), runTd, node('td', txt(run.status)), diaryTd, handoverCell(i.handover_id, null));
      return tr;
    })));
    host.append(card);
  }

  function select(next) {
    mode = next;
    for (const [key, tab, panel] of [['backward', 'tabBackward', 'panelBackward'], ['forward', 'tabForward', 'panelForward']]) {
      const on = key === next; $(tab).setAttribute('aria-selected', String(on)); $(tab).tabIndex = on ? 0 : -1; $(panel).hidden = !on;
    }
    $('result').replaceChildren(); message('Nhập mã rồi bấm Tìm. Dữ liệu chỉ được tải khi bấm Tìm.');
  }

  async function search() {
    const mine = ++ticket, backward = mode === 'backward';
    const value = (backward ? $('code') : $('lot')).value.trim();
    if (!value) { message(backward ? 'Nhập mã cần tra.' : 'Nhập mã lô nhập (N_NVL_…).', true); (backward ? $('code') : $('lot')).focus(); return; }
    const params = backward ? new URLSearchParams({ kind: $('kind').value, code: value }) : new URLSearchParams({ lot: value });
    setBusy(true); message('Đang tra cứu…'); $('result').replaceChildren(node('div', 'Đang tải…', 'trace-loading'));
    try {
      const data = await api((backward ? 'backward?' : 'forward?') + params);
      if (mine !== ticket) return;
      backward ? renderBackward(data) : renderForward(data);
      message('Đã tra cứu xong.');
    } catch (e) {
      if (mine !== ticket) return;
      $('result').replaceChildren(); message(e.message, true);
    } finally { if (mine === ticket) setBusy(false); }
  }

  $('tabBackward').onclick = () => select('backward');
  $('tabForward').onclick = () => select('forward');
  for (const [id, key] of [['tabBackward', 'ArrowRight'], ['tabForward', 'ArrowLeft']]) $(id).onkeydown = e => { if (e.key === key) { const next = id === 'tabBackward' ? 'forward' : 'backward'; select(next); $(next === 'forward' ? 'tabForward' : 'tabBackward').focus(); } };
  $('formBackward').onsubmit = e => { e.preventDefault(); mode = 'backward'; search(); };
  $('formForward').onsubmit = e => { e.preventDefault(); mode = 'forward'; search(); };
  $('kind').onchange = () => { $('code').placeholder = { run: 'Nhập mã LSX chính thức', diary: 'Nhập mã nhật ký (NKH_…)', ctdh: 'Nhập mã CTĐH' }[$('kind').value]; };
})();
