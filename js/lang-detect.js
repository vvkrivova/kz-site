/* Tian Way — язык определяется URL; переключатель языка остаётся доступным.
   Без автоматических языковых редиректов. Валюта и миграция настроек сохранены. */
(function () {
  var d = document.documentElement;
  var page = d.lang === 'en' ? 'en' : 'ru';
  var CUR_DEFAULT = { ru: 'KGS', en: 'KGS' };
  var cur = null;
  try {
    cur = localStorage.getItem('tianway_currency');
    var old = localStorage.getItem('tw-lang');
    if (old !== null) {
      if (localStorage.getItem('tianway_language') === null && (old === 'ru' || old === 'en')) {
        localStorage.setItem('tianway_language', old);
      }
      localStorage.removeItem('tw-lang');
    }
  } catch (e) { /* приватный режим */ }
  d.setAttribute('data-cur', /^(RUB|USD|KGS)$/.test(cur || '') ? cur : CUR_DEFAULT[page]);
  window.addEventListener('pageshow', function (e) {
    if (!e.persisted) return;
    var money;
    try { money = localStorage.getItem('tianway_currency'); } catch (err) { return; }
    if (/^(RUB|USD|KGS)$/.test(money || '') && money !== d.getAttribute('data-cur') && typeof window.setCurrency === 'function') {
      window.setCurrency(money, false);
    }
  });
}());
