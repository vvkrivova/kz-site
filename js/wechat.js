/* Tian Way — окно WeChat (QR-код, ID или ссылка с кнопкой «Скопировать»). Подключается сборкой только на языках
   с "wechat": true (data/i18n/languages.json). Без скрипта значок просто открывает ссылку WeChat. */
(function wechat() {
  const box = document.querySelector('[data-wechat-box]');
  if (!box) return;
  let opener = null;
  const focusable = () => [...box.querySelectorAll('button, a[href]')].filter((el) => el.getClientRects().length);
  const close = () => {
    if (box.hidden) return;
    box.hidden = true;
    document.documentElement.style.overflow = '';
    if (opener) opener.focus({ preventScroll: true });
  };
  document.querySelectorAll('[data-wechat]').forEach((a) => a.addEventListener('click', (e) => {
    e.preventDefault();
    opener = a;
    box.hidden = false;
    document.documentElement.style.overflow = 'hidden';
    box.querySelector('[data-wechat-close]').focus({ preventScroll: true });
  }));
  window.addEventListener('pagehide', () => { if (!box.hidden) { box.hidden = true; document.documentElement.style.overflow = ''; } });
  box.addEventListener('click', (e) => { if (e.target === box || e.target.closest('[data-wechat-close]')) close(); });
  document.addEventListener('keydown', (e) => {
    if (box.hidden) return;
    if (e.key === 'Escape') close();
    if (e.key === 'Tab') {                     // фокус не уходит из окна
      const list = focusable();
      if (!list.length) return;
      const last = list[list.length - 1];
      if (!box.contains(document.activeElement)) { e.preventDefault(); list[0].focus(); }
      else if (e.shiftKey && document.activeElement === list[0]) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); list[0].focus(); }
    }
  });
  const btn = box.querySelector('[data-wechat-copy]');
  if (!btn) return;
  const label = btn.textContent;
  let copyTimer = null;
  const copy = async (text) => {
    try { await navigator.clipboard.writeText(text); return true; } catch (e) { /* старый браузер или нет разрешения */ }
    const area = document.createElement('textarea');
    area.value = text; area.readOnly = true; area.style.cssText = 'position:fixed;opacity:0';
    box.append(area); area.select();
    try { area.setSelectionRange(0, text.length); } catch (e) { /* ничего */ }
    let ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { /* ничего */ }
    area.remove(); btn.focus({ preventScroll: true });
    return ok;
  };
  btn.addEventListener('click', async () => {
    if (!await copy(btn.dataset.wechatCopy)) return;
    btn.textContent = btn.dataset.done;
    clearTimeout(copyTimer);
    copyTimer = setTimeout(() => { btn.textContent = label; }, 1800);
  });
}());
