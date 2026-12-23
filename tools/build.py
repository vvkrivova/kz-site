"""
Tian Way — сборка сайта. Запускать после любых правок:  python3 tools/build.py

1. Страницы программ туров (tour-issyk-ring / -north / -winter): данные — data/tours.json,
   оформление — templates/tour.html (tools/build_tours.py); там же длительность и цена на карточках trips.html.
   Цены и занятые даты аренды (rent.html, rent-extras.html, data/rent-availability.js) — data/rent.json
   (tools/build_rent.py).
   Тексты из панели: главная (data/home.json), описания автодомов (data/rent.json), отзывы и маршруты
   (data/reviews.json, data/routes.json) — tools/build_content.py.
2. Шапка и подвал на всех страницах — из templates/header-contacts.html и templates/footer.html,
   контакты и подписи — data/site.json. У страницы остаются свои: логотип в шапке и цвет подвала
   (footer--light / footer--dark).
3. Метки версии ?v=… у файлов стилей и скриптов во всех страницах — по содержимому файла:
   метка меняется только у того файла, который изменился, и браузер заказчика сразу берет
   свежую версию (раньше метки меняли вручную).
4. Языковые версии — папки en/, zh/ … (tools/build_i18n.py; список языков — data/i18n/languages.json):
   тексты — data/i18n/<код>.json, надписи скриптов — data/i18n/<код>-scripts.json.
5. Короткие адреса: ссылки на страницы без «.html» (tools/clean_urls.py; сервер — .htaccess, tools/serve.py).
"""
import hashlib
import html
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from langs import DEFAULT, ENABLED, OTHERS  # noqa: E402


def fill(tpl: str, values: dict) -> str:
    def repl(m):
        if m.group(1) not in values:
            sys.exit(f'в шаблоне неизвестное поле {{{{{m.group(1)}}}}}')
        return values[m.group(1)]
    return re.sub(r'\{\{(\w+)\}\}', repl, tpl)


def apply_layout() -> None:
    sys.path.insert(0, str(ROOT / 'tools'))
    site = json.loads((ROOT / 'data' / 'site.json').read_text(encoding='utf-8'))
    # поле контактов очищено в панели (null) или удалено — пустая строка, сборка не падает
    fields = set(re.findall(r'\{\{(\w+)\}\}', (ROOT / 'templates' / 'header-contacts.html').read_text(encoding='utf-8')
                            + (ROOT / 'templates' / 'footer.html').read_text(encoding='utf-8'))) - {'theme', 'page', 'mod'}
    values = {k: '' for k in fields}
    values.update({k: html.escape(str(v)) for k, v in site.items() if not k.startswith('_') and v is not None})
    # документы: адреса — в data/site.json (панель «Контакты»); пусто или «#» — документа нет, ссылку не показываем
    # (ТЗ «Китайская версия»: не публиковать пустые ссылки). В подвале на месте оферты — пустая строка,
    # чтобы копирайт остался на одной линии с иконками; в согласиях форм прячется кусок «в соответствии с Согласием…»
    doc = lambda k: (str(site.get(k) or '').strip() if str(site.get(k) or '').strip() not in ('', '#') else '')
    values['offer_link'] = (f'<a href="{html.escape(doc("offer_url"))}">Публичная оферта</a>' if doc('offer_url')
                            else '<span class="footer__slot" aria-hidden="true">&nbsp;</span>')
    consent_url = doc('consent_url')
    consent_re = re.compile(r'<span class="consent-doc"[^>]*>(.*?)<a href="[^"]*">', re.S)

    def consent(m):
        if consent_url:
            return f'<span class="consent-doc">{m.group(1)}<a href="{html.escape(consent_url)}">'
        return f'<span class="consent-doc" hidden>{m.group(1)}<a href="#">'
    contacts = fill((ROOT / 'templates' / 'header-contacts.html').read_text(encoding='utf-8'), values)
    footer_tpl = (ROOT / 'templates' / 'footer.html').read_text(encoding='utf-8').rstrip('\n')
    # шапка: строка с логотипом остается своя у каждой страницы, телефон и соцсети — из шаблона
    # (только там, где они есть: на trips.html в шапке по макету один логотип)
    header_re = re.compile(r'(<header class="header[^"]*">\n[ ]*<a class="header__logo"[^\n]*\n)([ ]*<a class="header__phone".*?\n)([ ]*</header>)', re.S)
    footer_re = re.compile(r'[ ]*<footer class="footer footer--(light|dark)">.*?</footer>', re.S)
    lang_tpl = (ROOT / 'templates' / 'lang-switch.html').read_text(encoding='utf-8').rstrip('\n')
    # переключатель языка: между пометками <!-- язык [классы] --> … <!-- /язык --> (в шапке и на компьютерной обложке тура)
    lang_re = re.compile(r'([ ]*)<!-- язык( [\w -]+?)? -->.*?<!-- /язык -->', re.S)

    def lang_switch(m, page):
        ind, mod = m.group(1), (m.group(2) or '').strip()
        # пункты списка языков — из реестра data/i18n/languages.json (только включенные)
        items = '\n'.join(f'      <li><a href="{l["prefix"]}{page}" hreflang="{l["hreflang"]}" data-lang-link lang="{l["html_lang"]}"{" aria-current=" + chr(34) + "true" + chr(34) if l is DEFAULT else ""}>{l["name"]}</a></li>'
                          for l in ENABLED)
        body = fill(lang_tpl, {'page': page, 'mod': f' {mod}' if mod else '', 'lang_items': items, 'lang_short': DEFAULT['short']})
        body = '\n'.join(ind + line for line in body.split('\n'))
        return f'{ind}<!-- язык{" " + mod if mod else ""} -->\n{body}\n{ind}<!-- /язык -->'

    for page in sorted(ROOT.glob('*.html')):
        s = page.read_text(encoding='utf-8')
        new = header_re.sub(lambda m: m.group(1) + contacts + m.group(3), s)
        new = consent_re.sub(consent, new)
        new = lang_re.sub(lambda m: lang_switch(m, page.name), new)
        new, n = footer_re.subn(lambda m: fill(footer_tpl, {**values, 'theme': m.group(1)}), new)
        if n != 1:
            sys.exit(f'{page.name}: подвал не найден')
        if new != s:
            page.write_text(new, encoding='utf-8')
            print('шапка/подвал обновлены:', page.name)


def file_tag(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()[:8]


def stamp_versions() -> None:
    tags = {}
    ref = re.compile(r'((?:css|js|data)/[\w./-]+\.(?:css|js))\?v=[\w-]+')
    for page in sorted([*ROOT.glob('*.html'), *ROOT.glob('templates/*.html'), *[p for l in OTHERS for p in ROOT.glob(l['prefix'] + '*.html')]]):  # и шаблоны — чтобы туры не перештамповывались каждый раз
        s = page.read_text(encoding='utf-8')

        def repl(m):
            rel = m.group(1)
            if rel not in tags:
                f = ROOT / rel
                if not f.exists():
                    sys.exit(f'нет файла {rel} (ссылка в {page.name})')
                tags[rel] = file_tag(f)
            return f'{rel}?v={tags[rel]}'

        new = ref.sub(repl, s)
        if new != s:
            page.write_text(new, encoding='utf-8')
            print('метки обновлены:', page.relative_to(ROOT))


if __name__ == '__main__':
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'build_langs.py')], check=True)   # панель и сервер — по списку языков
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'build_tours.py')], check=True)
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'build_rent.py')], check=True)
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'build_content.py')], check=True)
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'build_privacy.py')], check=True)
    apply_layout()
    stamp_versions()
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'build_i18n.py')], check=True)
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'clean_urls.py')], check=True)
    stamp_versions()
    # SEO (04.12.2026, патч SEO-специалиста): title/description из data/seo.json, короткие H1, JSON-LD,
    # sitemap.xml без страниц с noindex — последним шагом, поверх готовых RU/EN страниц
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'build_seo.py')], check=True)
    # SEO 2.1 (08.12.2026, тот же специалист): только метаданные — title/description трех страниц, Open Graph и
    # Twitter, «Тяньвей» в разметке, подписи (alt) к фото автодомов. Строго после build_seo.py.
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'build_seo21.py'), '--root', str(ROOT)], check=True)
    print('готово')
