/* Shared navigation for native screens and the existing ERP shell. */
(() => {
  window.NAPACO_IDENTITY = fetch('/api/me', {cache:'no-store'}).then(async response => {
    if (response.status === 401) {
      location.assign('/login?next=' + encodeURIComponent(location.pathname + location.search));
      throw Error('Vui lòng đăng nhập.');
    }
    if (!response.ok) throw Error('Không đọc được tài khoản.');
    return response.json();
  });
  function el(tag, text, className) {
    const item = document.createElement(tag);
    if (text) item.textContent = text;
    if (className) item.className = className;
    return item;
  }
  function link(label, href, icon) {
    const item = el('a', '', 'erp-module-link'); item.href = href;
    const mark = el('span', icon, 'erp-module-icon'); mark.setAttribute('aria-hidden', 'true');
    item.append(mark, el('span', label));
    const current = location.pathname === '/users' || location.pathname.startsWith('/master/') || location.pathname.startsWith('/qc/') || location.pathname.startsWith('/settings/') || location.pathname.startsWith('/production/')
      ? location.pathname : '/?view=' + (new URLSearchParams(location.search).get('view') || 'index');
    if (href === current) item.setAttribute('aria-current', 'page');
    return item;
  }
  function group(title, entries) {
    const section = el('details', '', 'erp-nav-group erp-submenu');
    const summary = el('summary', '', 'erp-module-link erp-submenu-toggle');
    summary.append(el('span', entries[0][2], 'erp-module-icon'), el('span', title), el('span', '', 'erp-submenu-chevron'));
    const children = el('div', '', 'erp-submenu-links');
    entries.forEach(entry => children.append(link(...entry)));
    section.append(summary, children);
    section.open = !!children.querySelector('[aria-current="page"]');
    return section;
  }
  async function init() {
    let sidebar = document.getElementById('erpSidebar');
    if (!sidebar) {
      document.body.classList.add('erp-native-shell');
      const content = el('div', '', 'erp-native-content');
      for (const child of [...document.body.children]) {
        if (!['SCRIPT', 'STYLE', 'DIALOG'].includes(child.tagName)) content.append(child);
      }
      sidebar = el('aside', '', 'erp-sidebar erp-client-sidebar'); sidebar.id = 'erpSidebar';
      const top = el('div', '', 'erp-sidebar-top');
      const brand = el('a', 'NAPACO ERP', 'erp-brand-name'); brand.href = '/?view=index';
      const toggle = el('button', '☰ Menu', 'erp-menu-toggle'); toggle.type = 'button';
      toggle.setAttribute('aria-controls', 'erpModuleMenu'); toggle.setAttribute('aria-expanded', 'false');
      toggle.onclick = () => toggle.setAttribute('aria-expanded', String(sidebar.toggleAttribute('data-menu-open')));
      sidebar.onkeydown = event => {if(event.key === 'Escape') {sidebar.removeAttribute('data-menu-open');toggle.setAttribute('aria-expanded','false');toggle.focus();}};
      top.append(brand, toggle); sidebar.append(top);
      const nav = el('nav', '', 'erp-module-menu'); nav.id = 'erpModuleMenu'; nav.setAttribute('aria-label', 'Phân hệ');
      nav.append(group('Đơn hàng', [['Tổng quan','/?view=index','▦'],['Tạo đơn hàng','/?view=create','+'],['Định Hình','/?view=list','◫'],['Bế','/?view=be','✂']]),
        group('Nguyên Liệu', [['Tạo Đơn','/?view=film-create','+'],['Màng Đã Đặt','/?view=film','▤'],['Nhận Màng','/?view=film-receive','↓'],['Tồn Kho','/?view=film-stock','▥']]));
      sidebar.append(nav); document.body.prepend(sidebar, content);
    }
    const railToggle=el('button','','erp-rail-toggle');railToggle.type='button';railToggle.setAttribute('aria-controls','erpSidebar');sidebar.append(railToggle);
    const renderRail=()=>{const collapsed=document.body.classList.contains('erp-rail-collapsed');railToggle.textContent=collapsed?'❯':'❮';railToggle.title=collapsed?'Mở menu tổng':'Thu menu tổng';railToggle.setAttribute('aria-label',railToggle.title);railToggle.setAttribute('aria-expanded',String(!collapsed));};
    try{document.body.classList.toggle('erp-rail-collapsed',localStorage.getItem('napaco:sidebar:collapsed')==='true');}catch{}renderRail();railToggle.onclick=()=>{document.body.classList.toggle('erp-rail-collapsed');renderRail();try{localStorage.setItem('napaco:sidebar:collapsed',String(document.body.classList.contains('erp-rail-collapsed')));}catch{}};
    const nav = document.getElementById('erpModuleMenu');
    const master = group('Dữ Liệu Master', [['Khách Hàng','/master/customers','♙'],['Sản Phẩm','/master/products','▧'],['Nhà Cung Cấp','/master/suppliers','▣']]);
    master.id = 'erpMasterMenu'; (nav || sidebar).prepend(master);
    const panel = el('section', '', 'erp-account-panel'); sidebar.append(panel);
    try {
      const user = await window.NAPACO_IDENTITY;
      window.NAPACO_USER = user;
      if (user.permissions.includes('PRODUCTION_EDIT')) {
        for (const pending of sidebar.querySelectorAll('.erp-module-link[aria-disabled="true"]')) {
          if (pending.textContent.includes('Nhật Ký Định Hình')) pending.replaceWith(link('Nhật ký định hình', '/production/forming', '✎'));
        }
      }
      if (user.permissions.includes('PRODUCTION_EDIT')) {
        const diary = group('Nhật ký định hình', [['Tạo mới','/production/forming','✎'],['Danh sách','/production/runs','▤']]); diary.id = 'erpDiaryMenu';
        if (location.pathname === '/production/forming' && new URLSearchParams(location.search).get('edit_id')) {
          const links = diary.querySelectorAll('.erp-submenu-links a');
          links[0].removeAttribute('aria-current'); links[1].setAttribute('aria-current', 'page'); diary.open = true;
        }
        const host = nav || sidebar;
        const material = [...host.querySelectorAll(':scope > details')].find(item => item.querySelector('summary')?.textContent.includes('Nguyên Liệu'));
        if (material) material.after(diary); else host.append(diary);
        host.append(group('Kế hoạch', [['Định Hình','/production/schedule','▦'],['Dữ liệu nền','/production/planning','⚙'],['Lịch làm việc','/production/calendar-settings','◷'],['Chuẩn bị nhựa','/production/materials','▤'],['Bàn giao NVL','/production/handovers','⇄'],['Truy xuất','/production/trace','⌕']]));
      }
      const qcLinks = [];
      if (['PRODUCTION_EDIT','QC_VIEW','QC_CREATE','QC_EDIT'].some(code => user.permissions.includes(code))) { qcLinks.push(['Kiểm mẫu trước chạy','/production/samples','✓']); qcLinks.push(['Cần bổ sung','/production/pending','!']); }
      if (user.permissions.includes('QC_CREATE')) qcLinks.push(['Tạo Phiếu QC','/qc/create','+']);
      if (['QC_VIEW','QC_CREATE','QC_EDIT'].some(code => user.permissions.includes(code))) qcLinks.push(['Tạo Phiếu NCR/CAPA','/qc/ncr','◇']);
      if (qcLinks.length) {
        const qc = el('details', '', 'erp-submenu'); qc.id = 'erpQcMenu'; qc.open = location.pathname.startsWith('/qc/') || location.pathname === '/production/samples';
        const summary = el('summary', '', 'erp-module-link erp-submenu-toggle');
        summary.append(el('span','✓','erp-module-icon'), el('span','QC'), el('span','','erp-submenu-chevron'));
        const children = el('div','','erp-submenu-links'); qcLinks.forEach(entry => children.append(link(...entry)));
        qc.append(summary, children); (nav || sidebar).append(qc);
      }
      if (user.permissions.includes('USER_MANAGE')) {
        master.querySelector('.erp-submenu-links').prepend(link('User', '/users', '⚙'));
        if (location.pathname === '/users') master.open = true;
      }
      const recordLinks = [];
      if (user.permissions.includes('QC_VIEW')) recordLinks.push(['QC','/qc/list','▤']);
      if (['PRODUCTION_EDIT','MATERIAL_HANDOVER_ISSUE','FILM_RECEIVE_SIGN','MACHINE_RECEIVE_SIGN'].some(code => user.permissions.includes(code))) recordLinks.push(['Bàn giao NVL','/production/handovers','⇄']);
      if (recordLinks.length) {
        const qms = group('QMS', [['Hồ sơ','','▤']]); qms.id = 'erpQmsMenu';
        const holder = qms.querySelector('.erp-submenu-links'); holder.replaceChildren();
        const sub = el('details', '', 'erp-submenu'); sub.open = recordLinks.some(entry => entry[1] === location.pathname);
        const head = el('summary', '', 'erp-module-link erp-submenu-toggle'); head.append(el('span','▤','erp-module-icon'), el('span','Hồ sơ'), el('span','','erp-submenu-chevron'));
        const inner = el('div','','erp-submenu-links'); recordLinks.forEach(entry => inner.append(link(...entry))); sub.append(head, inner); holder.append(sub);
        if (sub.open) qms.open = true;
        (nav || sidebar).append(qms);
      }
      const settingLinks = [];
      if (user.permissions.includes('USER_MANAGE')) settingLinks.push(['Thư mục gốc Drive','/settings/drive','☁']);
      const settingQc = user.permissions.includes('QC_TEMPLATE_MANAGE') ? [['Quản lý Template QC','/qc/templates','▦']] : [];
      if (settingLinks.length || settingQc.length) {
        const setting = group('Setting', [...settingLinks, ...settingQc]); setting.id = 'erpSettingMenu';
        const links = setting.querySelector('.erp-submenu-links');
        if (settingQc.length) {
          links.querySelector('a[href="/qc/templates"]')?.remove();
          const sub = el('details', '', 'erp-submenu'); sub.open = location.pathname === '/qc/templates';
          const head = el('summary', '', 'erp-module-link erp-submenu-toggle'); head.append(el('span','✓','erp-module-icon'), el('span','QC'), el('span','','erp-submenu-chevron'));
          const inner = el('div','','erp-submenu-links'); inner.append(link(...settingQc[0])); sub.append(head, inner); links.append(sub);
          if (sub.open) setting.open = true;
        }
        (nav || sidebar).append(setting);
      }
      panel.append(el('strong', user.name), el('span', user.email || user.id), el('span', user.google_connected ? 'Google Drive: đã kết nối' : 'Google Drive: chưa kết nối'));
      const google = el('a', user.google_connected ? 'Đổi tài khoản Google' : 'Kết nối Google Drive');
      google.href = '/auth/google/start?next=' + encodeURIComponent(location.pathname + location.search); panel.append(google);
      const logout = el('button', 'Đăng xuất'); logout.type = 'button'; panel.append(logout);
      logout.onclick = async () => {
        logout.disabled = true;
        try {const result = await fetch('/api/logout', {method:'POST'}); if(!result.ok) throw Error('Không đăng xuất được.'); location.assign('/login');}
        catch(error) {logout.disabled = false; panel.append(el('span', error.message));}
      };
    } catch (error) {panel.textContent = error.message;}
    const scroll=el('div','','erp-sidebar-scroll');for(const child of [...sidebar.children])if(child!==railToggle)scroll.append(child);sidebar.prepend(scroll);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
