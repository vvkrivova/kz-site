/* Tian Way — язык определяется URL; переключатель языка остаётся доступным.
   Без автоматических языковых редиректов. Валюта и миграция настроек сохранены. */
(function () {
  var d = document.documentElement;
  var page = (d.lang || 'ru').toLowerCase().split('-')[0];   // 'zh-Hans' → 'zh'
  // валюта при первом визите (пока посетитель сам не выбрал) — по языку; строку пишет сборка из data/i18n/languages.json
  var CUR_DEFAULT = { ru: 'KGS', en: 'KGS', zh: 'CNY' };
  var cur = null;
  try {
    // свой выбор посетителя; нет — валюта, которую он видел на странице другого языка (переключатель языка)
    cur = localStorage.getItem('tianway_currency') || sessionStorage.getItem('tianway_currency_carry');
    var old = localStorage.getItem('tw-lang');
    if (old !== null) {
      if (localStorage.getItem('tianway_language') === null && /^(ru|en|zh)$/.test(old)) {
        localStorage.setItem('tianway_language', old);
      }
      localStorage.removeItem('tw-lang');
    }
  } catch (e) { /* приватный режим */ }
  d.setAttribute('data-cur', /^(RUB|USD|CNY|KGS)$/.test(cur || '') ? cur : (CUR_DEFAULT[page] || 'KGS'));
  window.addEventListener('pageshow', function (e) {
    if (!e.persisted) return;
    var money;
    try { money = localStorage.getItem('tianway_currency'); } catch (err) { return; }
    if (/^(RUB|USD|CNY|KGS)$/.test(money || '') && money !== d.getAttribute('data-cur') && typeof window.setCurrency === 'function') {
      window.setCurrency(money, false);
    }
  });
}());
