/* Hộp thoại ký hồ sơ giao nhận hai bên (nhận màng NCC, trả nhựa dư máy -> kho).
   Dùng: PartySign.open({segment:'film-receipts'|'returns', id, title, roles:[{role,label}], onClose}).
   Chỉ gọi API backend; không có nét ký thô nào được hiển thị lại. Ký là tùy chọn, bỏ qua chỉ để lại cờ thiếu bằng chứng. */
(() => {
  'use strict';
  const root = '/api/production/materials/';
  const node = (tag, text) => { const n = document.createElement(tag); if (text !== undefined) n.textContent = text; return n; };
  const DRIVE = { ok: 'Đã lưu hồ sơ lên Drive', pending: 'Hồ sơ chờ đẩy lên Drive', failed: 'Đẩy hồ sơ lên Drive lỗi' };
  const r2 = v => String(Math.round(Number(v) * 100) / 100);
  const localTime = v => { if (!v) return ''; const d = new Date(v); return isNaN(d) ? String(v) : d.toLocaleString('vi-VN'); };
  const validStroke = list => list.some(s => s.length >= 2 && s.some(p => p[0] !== s[0][0] || p[1] !== s[0][1]));

  async function api(path, options = {}) {
    const r = await fetch(root + path, { cache: 'no-store', ...options, headers: { 'Content-Type': 'application/json', ...options.headers } });
    if (r.status === 401) { location.assign('/login?next=' + encodeURIComponent(location.pathname + location.search)); throw Error('Phiên đăng nhập đã hết.'); }
    let data; try { data = await r.json(); } catch { throw Error('Máy chủ không trả dữ liệu hợp lệ.'); }
    if (!r.ok) throw Error(typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail));
    return data;
  }
  const post = (path, body) => api(path, { method: 'POST', headers: { 'Idempotency-Key': crypto.randomUUID() }, body: JSON.stringify(body) });

  function pad(label) {
    const wrap = node('section'), canvas = node('canvas'); let strokes = [], active = null;
    canvas.width = 900; canvas.height = 240; canvas.setAttribute('aria-label', 'Vùng ký: ' + label);
    canvas.style.cssText = 'display:block;width:100%;max-width:520px;height:120px;border:1px solid #777;background:#fff;touch-action:none';
    const draw = () => { const c = canvas.getContext('2d'); c.clearRect(0, 0, 900, 240); c.strokeStyle = '#183a68'; c.lineWidth = 2.5; c.lineCap = 'round';
      for (const s of strokes) { c.beginPath(); s.forEach(([x, y], i) => c[i ? 'lineTo' : 'moveTo'](x * 900, y * 240)); c.stroke(); } };
    const pt = e => { const r = canvas.getBoundingClientRect(); return [Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)), Math.max(0, Math.min(1, (e.clientY - r.top) / r.height))]; };
    canvas.onpointerdown = e => { if (strokes.length >= 100) return; e.preventDefault(); canvas.setPointerCapture(e.pointerId); active = [pt(e)]; strokes.push(active); };
    canvas.onpointermove = e => { if (active && active.length < 3000 && strokes.reduce((n, s) => n + s.length, 0) < 15000) { active.push(pt(e)); draw(); } };
    canvas.onpointerup = canvas.onpointercancel = () => { active = null; };
    const clear = node('button', 'Xóa nét ký'); clear.type = 'button'; clear.onclick = () => { strokes = []; draw(); };
    wrap.append(canvas, clear);
    return { el: wrap, canvas, strokes: () => strokes, signed: () => validStroke(strokes) };
  }

  function open(opts) {
    const dlg = node('dialog'); dlg.style.cssText = 'max-width:900px;width:94vw;max-height:92vh;overflow:auto';
    const title = node('h2', opts.title), msg = node('p'), err = node('p'), body = node('div');
    msg.setAttribute('role', 'status'); err.setAttribute('role', 'alert'); err.style.color = '#991b1b';
    const base = opts.segment + '/' + encodeURIComponent(opts.id);
    let busy = false, record = null;
    const close = node('button', 'Đóng'); close.type = 'button';
    close.onclick = () => { dlg.close(); };
    dlg.addEventListener('close', () => { dlg.remove(); opts.onClose?.(record); });
    dlg.append(title, msg, err, body, close);
    document.body.append(dlg); dlg.showModal();

    async function run(fn) {
      if (busy) return; busy = true; err.textContent = ''; dlg.querySelectorAll('button').forEach(b => { b.dataset.was = b.disabled ? '1' : ''; b.disabled = true; });
      try { await fn(); } catch (e) { err.textContent = e.message; }
      finally { busy = false; dlg.querySelectorAll('button').forEach(b => { b.disabled = b.dataset.was === '1'; }); }
    }

    function render() {
      body.replaceChildren(); const data = record, parties = data.parties || {};
      const missing = [];
      if (!data.complete) missing.push('chưa đủ chữ ký hai bên');
      if (!(data.photos || []).length) missing.push('chưa có ảnh cân/nhãn');
      if (data.actual_received_kg == null || data.actual_received_kg === '') missing.push('chưa nhập kg thực nhận');
      const flag = node('p', missing.length ? 'Thiếu bằng chứng: ' + missing.join('; ') + '. Vẫn có thể lưu, bổ sung sau.' : 'Bằng chứng đã đầy đủ.');
      flag.style.fontWeight = '600'; flag.style.color = missing.length ? '#92400e' : '#166534'; body.append(flag);

      const grid = node('div'); grid.style.cssText = 'display:flex;flex-wrap:wrap;gap:18px';
      const pending = [];
      for (const r of opts.roles) {
        const box = node('section'); box.style.cssText = 'flex:1;min-width:260px'; box.append(node('h3', r.label));
        const proof = parties[r.role];
        if (proof) { box.append(node('p', 'Đã ký: ' + (proof.signer_name || proof.name || '')), node('small', 'Lúc ' + localTime(proof.signed_at))); }
        else {
          const nameInput = window.SignerName ? window.SignerName.field() : null, p = pad(r.label);
          if (nameInput) box.append(nameInput.label);
          box.append(p.el); pending.push({ role: r.role, label: r.label, nameInput, pad: p });
        }
        grid.append(box);
      }
      body.append(grid);

      const kgLabel = node('label', 'Kg thực nhận (tùy chọn) '), kg = node('input');
      kg.type = 'number'; kg.min = '0.01'; kg.step = '0.01'; kg.inputMode = 'decimal'; kg.value = data.actual_received_kg ? r2(data.actual_received_kg) : '';
      kgLabel.append(kg);
      const noteLabel = node('label', 'Ghi chú (tùy chọn) '), note = node('textarea'); note.maxLength = 1000; note.value = data.note || ''; noteLabel.append(note);
      body.append(kgLabel, noteLabel);

      if (pending.length) {
        const hint = node('p', 'Mỗi bên nhập tên và ký riêng; hai tên không được trùng nhau. Có thể ký từng bên, hoặc đóng hộp thoại để bỏ qua.'); body.append(hint);
        const sign = node('button', 'Ký xác nhận'); sign.type = 'button';
        sign.onclick = () => run(async () => {
          const todo = pending.filter(x => x.pad.signed());
          if (!todo.length) throw Error('Hãy ký ít nhất một bên, hoặc đóng hộp thoại để bỏ qua.');
          for (const x of todo) if (!x.nameInput.valid()) throw Error('Hãy nhập tên người ký (2–80 ký tự) cho: ' + x.label + '.');
          for (const x of todo) {
            const payload = { role: x.role, signer_name: x.nameInput.value(), signature: x.pad.strokes(), note: note.value.trim() };
            if (kg.value !== '') payload.actual_received_kg = r2(kg.value);
            record = await post(base + '/sign', payload); window.SignerName?.remember(payload.signer_name);
          }
          msg.textContent = 'Đã lưu chữ ký.'; render();
        });
        body.append(sign);
      }

      body.append(photoBlock(data), driveBlock(data));
    }

    function photoBlock(data) {
      const box = node('section'); box.append(node('h3', 'Ảnh cân / nhãn (tùy chọn)'));
      const list = data.photos || [];
      box.append(node('p', list.length ? list.length + ' ảnh đã đính kèm: ' + list.map(p => p.name).join(', ') : 'Chưa có ảnh.'));
      const file = node('input'); file.type = 'file'; file.accept = 'image/jpeg,image/png,image/webp'; file.setAttribute('aria-label', 'Chọn ảnh cân hoặc nhãn');
      const kind = node('select'); for (const [v, t] of [['scale', 'Ảnh cân'], ['label', 'Ảnh nhãn'], ['other', 'Khác']]) kind.append(new Option(t, v));
      const add = node('button', 'Đính ảnh'); add.type = 'button';
      add.onclick = () => run(async () => {
        const f = file.files[0]; if (!f) throw Error('Chọn một ảnh JPEG, PNG hoặc WEBP.');
        if (f.size > 4 * 1024 * 1024) throw Error('Ảnh tối đa 4 MB.');
        const b64 = await new Promise((res, rej) => { const fr = new FileReader(); fr.onload = () => res(String(fr.result).split(',')[1]); fr.onerror = () => rej(Error('Không đọc được ảnh.')); fr.readAsDataURL(f); });
        record = await post(base + '/photos', { name: f.name.slice(0, 120), data: b64, kind: kind.value }); msg.textContent = 'Đã đính ảnh.'; render();
      });
      box.append(file, kind, add); return box;
    }

    function driveBlock(data) {
      const box = node('section'), rec = data.record || {}, st = rec.drive_status;
      box.append(node('h3', 'Hồ sơ Drive'));
      if (!st) { box.append(node('p', data.complete ? 'Chưa có hồ sơ.' : 'Hồ sơ PDF được tạo sau khi đủ chữ ký hai bên.')); return box; }
      box.append(node('p', (DRIVE[st] || st) + (rec.stale ? ' (phiếu đã sửa, cần đẩy lại)' : '')));
      if (rec.drive_url && /^https:\/\//.test(rec.drive_url)) { const a = node('a', 'Mở hồ sơ trên Drive'); a.href = rec.drive_url; a.target = '_blank'; a.rel = 'noopener'; box.append(a); }
      if (rec.drive_error) { const e = node('p', rec.drive_error); e.style.color = '#991b1b'; box.append(e); }
      if (st !== 'ok' || rec.stale) {
        const retry = node('button', 'Thử lại'); retry.type = 'button';
        retry.onclick = () => run(async () => { record = await post(base + '/drive/retry', {}); msg.textContent = 'Đã gửi lại hồ sơ.'; render(); });
        box.append(retry);
      }
      return box;
    }

    msg.textContent = 'Đang tải…';
    run(async () => { record = await api(base + '/record'); msg.textContent = ''; render(); });
  }
  window.PartySign = { open };
})();
