(() => {
  const $ = id => document.getElementById(id), form = $('templateForm');
  let selected = null, items = [], page = 1, query = '', busy = false;
  let sourceEpoch = 0;
  const element = (tag, text) => {const node = document.createElement(tag); if (text != null) node.textContent = text; return node;};
  function message(text) {$('message').textContent = text;}
  async function api(url, options = {}) {
    const started=performance.now();let response;
    try {
    response = await fetch(url, {cache:'no-store', ...options});
    let body;
    try {body = await response.json();}
    catch {throw Error('Không đọc được phản hồi máy chủ (HTTP ' + response.status + '). Vui lòng thử lại.');}
    if (response.status === 401) location.assign('/login?next=' + encodeURIComponent(location.pathname));
    if (!response.ok) throw Error(typeof body.detail === 'string' ? body.detail :
      (body.detail || []).map(item => item.msg).join('; ') || 'Không thực hiện được yêu cầu.');
    return body;
    } finally {
      console.info('QC_TEMPLATE_PERF',{operation:options.method||'GET',step:url.split('?')[0].split('/').pop(),ms:Math.round(performance.now()-started),status:response?.status||0,trace:response?.headers.get('X-QC-Trace')||''});
    }
  }
  async function work(action, label='Đang xử lý template. Vui lòng chờ hệ thống hoàn tất…') {
    if (busy) return;
    busy = true;
    const started=performance.now();
    const main=document.querySelector('main'),overlay=$('templateBusy');
    const priorInert=main.inert;main.inert=true;main.setAttribute('aria-busy','true');
    overlay.hidden=false;overlay.textContent=label;
    const controls = [...document.querySelectorAll('button,input,select')];
    const disabled = controls.map(node => node.disabled);
    controls.forEach(node => {node.disabled = true;});
    message('Đang xử lý…');
    try {await action();} catch (error) {message(error.message);}
    finally {overlay.hidden=true;main.inert=priorInert;main.removeAttribute('aria-busy');controls.forEach((node, index) => {node.disabled = disabled[index];}); busy = false; pagination(); syncLock(); window.dispatchEvent(new Event('qc-template-work-finished'));console.info('QC_TEMPLATE_PERF',{operation:'ui.work',ms:Math.round(performance.now()-started)});}
  }
  let hasMore = false;
  function pagination() {$('previous').disabled = busy || page <= 1; $('next').disabled = busy || !hasMore;}
  function clearPreview() {
    sourceEpoch++; $('previewPanel').hidden = true; $('sheetPreview').replaceChildren(); $('sourceInfo').textContent = '';
  }
  function edit(row) {
    if (busy) return;
    selected = row; form.reset();
    form.elements.object_type.querySelector('[data-legacy-setup]')?.remove();
    if(row?.object_type==='SETUP'){const legacy=new Option('SETUP · dữ liệu cũ','SETUP');legacy.dataset.legacySetup='true';form.elements.object_type.append(legacy);}
    if (row) for (const key of ['form_code','form_name','check_type','object_type','product_id','version','status']) form.elements[key].value = row[key] ?? '';
    form.elements.spreadsheet.value = row?.spreadsheet_id || '';
    $('editorTitle').textContent = row ? 'Sửa template ' + row.form_code : 'Thêm template mới';
    $('save').textContent = row ? 'Lưu thay đổi' : 'Đăng ký template';
    clearPreview(); message('');
    syncLock(); window.dispatchEvent(new Event('qc-template-selected'));
    $('editor').scrollIntoView({behavior:'smooth'});
  }
  function syncLock() {
    for(const node of form.querySelectorAll('input,select'))node.disabled=busy||!!selected?.is_used;
    form.elements.version.disabled=busy||!!selected;
    $('save').disabled=busy||!!selected?.is_used;
  }
  async function load(targetPage, keyword = query) {
    const data = await api('/api/qc/templates?' + new URLSearchParams({q:keyword,page:targetPage}));
    items = data.items; page = targetPage; query = keyword; hasMore = data.has_more;
    $('templates').replaceChildren(...items.map(row => {
      const tr = element('tr');
      for (const value of [row.form_code + ' · v' + row.version,row.form_name,row.check_type,row.object_type || 'Tất cả',row.product_id || 'Áp dụng chung',row.spreadsheet_id,row.status]) tr.append(element('td', value));
      const actions = element('td'), open = element('button','Mở / xác nhận mapping'), preview = element('button','Xem trước');
      open.type = preview.type = 'button'; open.onclick = () => edit(row);
      preview.onclick = () => {edit(row);work(async () => {
        clearPreview(); const data = await api('/api/qc/templates/' + encodeURIComponent(row.id) + '/preview');
        showPreview(data); message('Đã đọc template ' + row.form_code + '.');
      });};
      actions.append(open, preview); tr.append(actions); return tr;
    }));
    $('listHint').textContent = items.length ? items.length + ' template trên trang này.' : 'Không có template phù hợp.';
    $('pageInfo').textContent = 'Trang ' + page;
  }
  function showPreview(data) {
    window.QCSheetPreview.render($('sheetPreview'), data);
    $('previewInfo').textContent = data.title + ' · Tab đầu tiên: ' + data.sheet_title + (data.frozen_snapshot ? ' · Bản chụp đã phê duyệt' : ' · Google: ' + (data.google_email || '')) +
      (data.truncated ? ' · Giới hạn vùng A1, tối đa 500 hàng × 60 cột; có thể chưa hiển thị hết bảng.' : '');
    $('previewPanel').hidden = false;
  }
  async function inspect(preview) {
    const spreadsheet = form.elements.spreadsheet.value.trim();
    if (!spreadsheet) throw Error('Hãy nhập Spreadsheet ID hoặc URL.');
    clearPreview(); const epoch = sourceEpoch;
    const data = await api('/api/qc/templates/inspect', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({spreadsheet,preview})});
    if (epoch !== sourceEpoch) return;
    $('sourceInfo').textContent = 'Đọc thành công: ' + data.title + ' · ' + data.sheet_title + ' · SHEET_ID: ' + data.sheet_id + ' · ' + (data.google_email || '');
    if (preview) showPreview(data);
    message('Kết nối thành công. Google Sheets gốc chỉ được đọc.');
  }
  $('search').onsubmit = event => {event.preventDefault(); work(async () => {await load(1, $('query').value.trim()); message('Đã tải danh sách.');});};
  $('previous').onclick = () => work(async () => {await load(page - 1); message('Đã tải danh sách.');});
  $('next').onclick = () => work(async () => {await load(page + 1); message('Đã tải danh sách.');});
  $('newTemplate').onclick = () => edit(null);
  $('connection').onclick = () => work(() => inspect(false));
  $('preview').onclick = () => work(() => inspect(true));
  form.elements.spreadsheet.addEventListener('input', clearPreview);
  form.onsubmit = event => {
    event.preventDefault();
    // Capture before work() disables controls (disabled fields are absent from FormData).
    const values = Object.fromEntries(new FormData(form));
    values.product_id ||= null; values.object_type ||= null; values.version = Number(values.version);
    if(selected){values.version=selected.version;if(selected.approved_at)values.status='DRAFT';}
    values.expected_updated_at = selected?.updated_at || null;
    const identifier = selected?.id;
    work(async () => {
      const row = await api('/api/qc/templates' + (identifier ? '/' + encodeURIComponent(identifier) : ''),
        {method:identifier?'PUT':'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(values)});
      selected = row; $('editorTitle').textContent = 'Sửa template ' + row.form_code; $('save').textContent = 'Lưu thay đổi';
      form.elements.status.value=row.status;
      await load(1, ''); $('query').value = '';
      window.dispatchEvent(new Event('qc-template-selected'));
      message('Đã đăng ký ' + row.form_code + ' ở trạng thái ' + row.status + '. Mapping mới sẽ tự đọc từ Google Sheets. Kiểm tra đề xuất rồi Lưu để phê duyệt và kích hoạt.');
    });
  };
  window.QCTemplateAdmin = {api, work, message, selected:()=>selected, busy:()=>busy,
    update(row){selected={...selected,...row};syncLock();},
    refresh:()=>load(1,query),
    newVersion(){
      if(busy||!selected)return;
      const prior=selected;edit(null);
      form.elements.form_code.value=prior.form_code.replace(/_V\d+$/, '')+'_V'+(prior.version+1);
      form.elements.version.value=prior.version+1;form.elements.form_name.value=prior.form_name;
      form.elements.check_type.value=prior.check_type;form.elements.object_type.value=prior.object_type==='SETUP'?'HUT':prior.object_type||'';
      form.elements.product_id.value=prior.product_id||'';
      message('Nhập Spreadsheet ID riêng cho phiên bản mới. Mapping và phê duyệt sẽ được thực hiện lại.');
    }};
  window.NAPACO_IDENTITY.then(user => {
    if (!user.permissions.includes('QC_TEMPLATE_MANAGE')) {
      document.querySelectorAll('main button,main input,main select').forEach(node => {node.disabled=true;});
      message('Bạn chưa có quyền quản lý template QC.');
    }
  }).catch(error => message(error.message));
})();
