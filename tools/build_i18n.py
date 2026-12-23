"""
Tian Way — языковые версии сайта (en/, zh/ …). Запускается из tools/build.py, руками не нужно.
Какие языки есть — реестр data/i18n/languages.json (tools/langs.py); до 21.12.2026 это был tools/build_en.py.

Как устроено: русские страницы — главные. Из каждой (index.html, rent.html …) для каждого языка собирается
<префикс>/<та же>.html (en/rent.html, zh/rent.html):
  • тексты заменяются по словарю data/i18n/<код>.json — пары «русский текст → перевод»;
    кусок текста — это абзац/заголовок/надпись целиком, вместе с <b>, <br>, <small> и т. п. внутри
    (в переводе эти теги нужно сохранить); пробелы и переносы строк в ключе не важны;
  • переводятся и подписи в атрибутах: alt, title, aria-label, placeholder, content (описание страницы),
    data-tip / data-pick;
  • пути к картинкам, стилям и скриптам получают «../» (страницы лежат на уровень глубже),
    ссылки на другие страницы остаются как есть — ведут на страницы того же языка;
  • надписи, которые пишут скрипты (календарь, формы, корзина), — словарь data/i18n/<код>-scripts.json,
    из него собирается data/i18n/<код>-scripts.js и подключается перед js/main.js;
  • тексты из панели (главная, автодома, туры) — переводы из data/i18n/cms-<код>.json (собирает tools/build_content.py),
    политика — data/i18n/privacy-<код>.json (tools/build_privacy.py); они важнее словаря <код>.json;
  • данные главной (отзывы, маршруты) — копии data/reviews.<код>.js, data/routes.<код>.js;
  • картинки с русским текстом — копия img/<имя>.<код>.webp рядом, если есть.

Если для текста нет перевода — страница собирается с русским текстом, а сборка пишет, чего не хватает
(полный список — в data/i18n/missing.txt; файла нет, если все переведено).
"""
import hashlib
import html
import json
import re
import shutil
from pathlib import Path

from langs import ALL, BY_CODE, DEFAULT, DISABLED, ENABLED, OTHERS, ROOT, SITE, page_url, short_url

CYR = re.compile('[А-Яа-яЁё]')
INLINE = {'b', 'i', 'em', 'strong', 'br', 'small', 'sup', 'sub', 'nobr', 'wbr'}
TEXT_ATTRS = ('alt', 'title', 'aria-label', 'placeholder', 'content', 'data-tip', 'data-pick', 'data-done')
# эти подписи вещей аренды не переводятся в разметке, а попадают в словарь скриптов (см. build_scripts_dict)
STORE_ATTRS = ('data-title', 'data-label', 'data-note')
PATH_ATTRS = ('src', 'href', 'srcset', 'data-full', 'poster')
TOKEN = re.compile(r'<!--.*?-->|<script\b[^>]*>.*?</script>|<style\b[^>]*>.*?</style>|<[^>]+>|[^<]+', re.S)
TAG = re.compile(r'^<(/?)([a-zA-Z][\w-]*)')
NUM = r'(\d+(?:(?:\s|&nbsp;)\d{3})*)'

# цены и пара служебных надписей переводятся сами, без словаря (их меняют в панели)
PRICE_WORDS = {l['code']: l.get('price_words') or BY_CODE['en']['price_words'] for l in ALL if l is not DEFAULT}   # реестр языков
LANG_NAMES = {l['name'] for l in ALL}   # названия языков в переключателе не переводятся


def tag(rel: str) -> str:
    """метка версии файла — как в tools/build.py (по содержимому)"""
    return hashlib.md5((ROOT / rel).read_bytes()).hexdigest()[:8]


def norm(s: str) -> str:
    return re.sub(r'\s+', ' ', s).strip()


def read_json(rel: str) -> dict:
    f = ROOT / rel
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}


class Translator:
    def __init__(self, words: dict, code: str = 'en'):
        self.code = code
        self.words = {norm(k): v for k, v in words.items() if not k.startswith('_')}
        self.missing = {}   # текст → страницы
        self.page = ''

    def get(self, text: str) -> str:
        key = norm(text)
        if key in LANG_NAMES:
            return text
        if key in self.words:
            return self.words[key]
        price = self.price(key, self.code)
        if price:
            return price
        self.missing.setdefault(key, set()).add(self.page)
        return text

    @staticmethod
    def price(key: str, code: str = 'en'):
        """«от 1 150 $» → «from $1,150», «<small>от</small> 50&nbsp;$» → «<small>from</small> $50»,
        «21 900 сом» → «21,900 KGS», «Цена уточняется» → «Price to be confirmed» (по-китайски — 价格待确认 и т. д.)"""
        w = PRICE_WORDS.get(code)
        if not w:
            return None
        if key == 'Цена уточняется':
            return w['ask']
        call = re.fullmatch(r'Позвонить: ([+\d ()-]+)', key)
        if call:
            return w['call'].format(call.group(1))
        # сомы (ТЗ № 1): «21 900 сом» → «21,900 KGS», «от 139 900 сом» → «from 139,900 KGS»
        m = re.fullmatch(r'(от\s+)?' + NUM + r'(?:\s|&nbsp;)сом', key)
        if m:
            n = '{:,} KGS'.format(int(re.sub(r'\s|&nbsp;', '', m.group(2))))
            return w['from'].format(n) if m.group(1) else n
        m = re.fullmatch(r'(<small>)?от(</small>)?\s+' + NUM + r'(?:\s|&nbsp;)?\$', key)
        if not m:
            return None
        num = re.sub(r'\s|&nbsp;', '', m.group(3))
        money = '$' + (f'{int(num):,}' if num.strip('0') else ','.join([num[:-3], num[-3:]]) if len(num) > 3 else num)
        return w['from_small'].format(s1=m.group(1) or '', s2=m.group(2) or '', m=money)

    # --- текст между тегами: собираем куски вместе со «строчными» тегами (<b>, <br> …) ---
    def units(self, tokens):
        out, buf = [], []

        def flush():
            if not buf:
                return
            raw = ''.join(buf)
            buf.clear()
            plain = re.sub(r'<[^>]+>', '', raw)
            if not CYR.search(plain):
                out.append(raw)
                return
            lead = raw[:len(raw) - len(raw.lstrip())]
            trail = raw[len(raw.rstrip()):]
            out.append(lead + self.get(raw.strip()) + trail)

        for t in tokens:
            if t.startswith('<!--') or t.startswith('<script') or t.startswith('<style') or t.startswith('<!'):
                flush(); out.append(t); continue
            m = TAG.match(t)
            if m:
                if m.group(2).lower() in INLINE:
                    buf.append(t)
                else:
                    flush(); out.append(self.attrs(t))
                continue
            buf.append(t)
        flush()
        return out

    def attrs(self, tag: str) -> str:
        def repl(m):
            name, val = m.group(1), m.group(2)
            if CYR.search(val) or norm(val) in self.words:
                val = self.get(val).replace('"', '&quot;')
            return f' {name}="{val}"'
        return re.sub(r'\s(' + '|'.join(TEXT_ATTRS) + r')="([^"]*)"', repl, tag)


def is_local_file(v: str) -> bool:
    """путь к файлу (картинка, стиль, скрипт), а не ссылка на страницу сайта: ссылки на страницы
    (trips.html, trips, trips?trip=ring#custom, ./ — главная) на переведенной странице остаются как есть —
    они ведут на страницы того же языка"""
    if not v or re.match(r'^(#|/|[a-z]+:|\.\./)', v) or v in ('./', '.'):
        return False
    base = re.split(r'[?#]', v, maxsplit=1)[0]
    if base.endswith('.html') or (ROOT / f'{base}.html').exists():
        return False
    return True


def rewrite_paths(tag: str) -> str:
    def repl(m):
        name, val = m.group(1), m.group(2)
        if name == 'srcset':
            val = ', '.join(('../' + p.strip()) if is_local_file(p.strip().split(' ')[0]) else p.strip() for p in val.split(','))
        elif is_local_file(val):
            val = '../' + val
        return f' {name}="{val}"'
    tag = re.sub(r'\s(' + '|'.join(PATH_ATTRS) + r')="([^"]*)"', repl, tag)
    tag = re.sub(r'url\((["\']?)(?!data:|https?:|/|\.\./)([^)"\']+)\1\)', r'url(\1../\2\1)', tag)
    # путь в content у <meta property="og:image"> (не og:image:width / :height — там числа)
    if tag.startswith('<meta') and 'property="og:image"' in tag:
        tag = re.sub(r'content="(?!https?:)([^"]+)"', lambda m: f'content="{SITE}{m.group(1)}"', tag)
    return tag


def lang_head(name: str, lang: dict) -> str:
    """ссылки на версии страницы (для поисковиков) и скрипт языка/валюты.
    canonical — главный адрес этой страницы на tianway.kg: копия сайта на GitHub Pages (vvkrivova.github.io/kz-site)
    для поисковиков не дубль, а копия tianway.kg"""
    alts = ''.join(f'  <link rel="alternate" hreflang="{l["hreflang"]}" href="{page_url(name, l)}">\n' for l in ENABLED)
    return (f'  <!-- языки: альтернативные версии и автовыбор (собирает tools/build.py) -->\n'
            f'  <link rel="canonical" href="{page_url(name, lang)}">\n'
            + alts +
            f'  <link rel="alternate" hreflang="x-default" href="{page_url(name, DEFAULT)}">\n'
            f'  <script src="{{root}}js/lang-detect.js?v={tag("js/lang-detect.js")}"></script>\n'
            '  <!-- /языки -->\n')


LANG_BLOCK = re.compile(r'  <!-- языки: .*?<!-- /языки -->\n', re.S)


def add_lang_head(s: str, name: str, lang: dict) -> str:
    """вставляет блок языков перед </head> (повторно — заменяет)"""
    block = lang_head(name, lang).replace('{root}', '' if lang is DEFAULT else '../')
    s = LANG_BLOCK.sub('', s)
    return s.replace('</head>', block + '</head>', 1)


def add_wechat(s: str, lang: dict) -> str:
    """WeChat (ТЗ «Китайская версия», п. 3): значок в шапке и подвале и окно с QR-кодом — на языках с "wechat": true.
    Данные — data/site.json (панель «Контакты»): wechat_show, wechat_id, wechat_url, wechat_qr. Нет ни ссылки, ни QR,
    ни ID или показ выключен — на странице нет ничего. Тексты — русские, переводятся вместе со страницей."""
    site = read_json('data/site.json')
    val = lambda k: str(site.get(k) or '').strip()
    qr = val('wechat_qr').lstrip('/')
    if qr and not (ROOT / qr).is_file():
        print(f'WeChat: нет картинки {qr} — показываем без QR-кода')
        qr = ''
    wid, url = val('wechat_id'), val('wechat_url')
    if not url.startswith('https://'):
        url = ''
    if not lang.get('wechat') or not site.get('wechat_show') or not (wid or url or qr):
        return s
    esc = html.escape
    # у картинок нет меток версий и они хранятся в браузере 30 дней — у QR метка своя, чтобы замена дошла сразу
    qr_src = f'{qr}?v={tag(qr)}' if qr else ''
    href = esc(url or qr_src or '#')
    link = lambda cls: (f'<a {cls}href="{href}" target="_blank" rel="noopener" data-wechat aria-label="Написать в WeChat">'
                        '<img src="img/social-wechat.svg" alt=""></a>')
    s, n = re.subn(r'([ \t]*)(<a class="header__social header__social--ig")',
                   lambda m: m.group(1) + link('class="header__social header__social--wc" ') + '\n' + m.group(1) + m.group(2), s)
    if n:
        s = re.sub(r'<header class="header(?=[ "])', '<header class="header header--wechat', s)
    s = re.sub(r'(<div class="footer__social">\n)([ \t]*)', lambda m: m.group(1) + m.group(2) + link('') + '\n' + m.group(2), s)
    box = (ROOT / 'templates' / 'wechat.html').read_text(encoding='utf-8')
    drop = lambda pat: re.sub(r'[ \t]*' + pat + r'\n', '', box, flags=re.S)
    if not wid:
        box = drop(r'<p class="wechat__id">.*?</p>')
    if not qr:
        box = drop(r'<img class="wechat__qr"[^>]*>')
        box = drop(r'<a class="wechat__btn wechat__btn--line"[^>]*>.*?</a>')
        box = drop(r'<p class="wechat__text[^>]*>.*?</p>')
    if not (wid or url):
        box = drop(r'<button class="wechat__btn".*?</button>')
    if not url:
        box = drop(r'<a class="wechat__open".*?</a>')
    qr_ext = Path(qr).suffix if qr else '.png'
    for k, v in {'qr': qr_src, 'qr_ext': qr_ext, 'id': wid, 'url': url, 'copy': wid or url,
                 'copy_label': 'Скопировать ID' if wid else 'Скопировать ссылку'}.items():
        box = box.replace('{{' + k + '}}', esc(v))
    css, js = 'css/wechat.css', 'js/wechat.js'
    s = s.replace('</head>', f'  <link rel="stylesheet" href="{css}?v={tag(css)}">\n</head>', 1)
    return s.replace('</body>', box + f'<script src="{js}?v={tag(js)}"></script>\n</body>', 1)


def build_page(src: Path, tr: Translator, lang: dict) -> str:
    code = lang['code']
    tr.page = src.name
    raw = re.sub(r'\n?[ ]*<!-- TW SEO JSON-LD -->.*?<!-- /TW SEO JSON-LD -->\n?', '\n', src.read_text(encoding='utf-8'), flags=re.S)
    s = add_wechat(raw, lang)
    tokens = TOKEN.findall(s)
    assert ''.join(tokens) == s, f'{src.name}: разбор страницы не сошелся'
    tokens = tr.units(tokens)
    out = []
    for t in tokens:
        if t.startswith('<') and not t.startswith('<!--') and not t.startswith('<style'):
            if t.startswith('<script'):
                head, _, rest = t.partition('>')
                t = rewrite_paths(head + '>') + rest
            else:
                t = rewrite_paths(t)
        out.append(t)
    s = ''.join(out)
    # китайский: пробел у переноса строки (« <br>» — на телефоне часть <br> скрыта) между иероглифами не нужен —
    # «房车 租赁» → «房车租赁»
    if lang.get('cjk'):
        CJ = '[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]'
        s = re.sub(r'(?<=' + CJ + r')[ \t]+(<br\b[^>]*>)', r'\1', s)
        s = re.sub(r'(<br\b[^>]*>)[ \t]+(?=' + CJ + r')', r'\1', s)
        # пробел перед китайской запятой/точкой не нужен; точка после «《документ》» — китайская
        s = re.sub(r'(?<=[>\S])[ \t]+(?=[，。、；：！？])', '', s)
        s = re.sub(r'(》</a>)\.', r'\1。', s)
    # цены: «2&nbsp;$» → «$2» (в тексте страниц; переводы с «$» уже в нужном виде)
    s = re.sub(r'(?<![\w$.,])(\d+)&nbsp;\$', r'$\1', s)
    s = s.replace(f'<html lang="{DEFAULT["html_lang"]}">', f'<html lang="{lang["html_lang"]}">', 1)
    s = s.replace(f'content="{DEFAULT["og_locale"]}"', f'content="{lang["og_locale"]}"')
    # переключатель языка: русская версия — уровнем выше, своя — рядом, другие — в соседних папках
    for l in ENABLED:
        href = src.name if l is lang else '../' + l['prefix'] + src.name
        cur = ' aria-current="true"' if l is lang else ''
        s = re.sub(r'href="[^"]*"(\s+hreflang="' + re.escape(l['hreflang']) + r'"\s+data-lang-link\s+lang="[^"]*")(?: aria-current="true")?',
                   lambda m: f'href="{href}"{m.group(1)}{cur}', s)
    s = re.sub(r'(<span class="lang__cur">)[^<]*', lambda m: m.group(1) + lang['short'], s)

    # данные главной — копии на языке страницы, если есть
    def data_lang(m):
        rel = m.group(1)
        loc = rel[:-3] + f'.{code}.js'
        return f'src="../{loc}' if (ROOT / loc).exists() else m.group(0)
    s = re.sub(r'src="\.\./(data/[\w-]+\.js)', data_lang, s)

    # картинки с русским текстом: если рядом лежит копия img/<имя>.<код>.<расширение> — берем ее
    def img_lang(m):
        path, ext = m.group(1), m.group(2)
        return f'src="../{path}.{code}.{ext}"' if (ROOT / f'{path}.{code}.{ext}').exists() else m.group(0)
    s = re.sub(r'src="\.\./(img/[\w/.-]+?)\.(webp|png|jpg|svg)"', img_lang, s)
    # свои поправки языка (css/lang-<код>.css: межстрочные интервалы иероглифов и т. п.) — последними стилями
    extra = f'css/lang-{code}.css'
    if (ROOT / extra).exists():
        s = s.replace('</head>', f'  <link rel="stylesheet" href="../{extra}?v={tag(extra)}">\n</head>', 1)
    # надписи скриптов — перед js/main.js
    rel = f'data/i18n/{code}-scripts.js'
    s = s.replace('<script src="../js/main.js', f'<script src="../{rel}?v={tag(rel)}"></script>\n  <script src="../js/main.js', 1)
    return s


def build_scripts_dict(code: str, extra=None) -> None:
    words = read_json(f'data/i18n/{code}-scripts.json')
    words = {k: v for k, v in words.items() if not k.startswith('_')}
    for k, v in (extra or {}).items():
        words.setdefault(k, v)
    js = (f'/* Собирается из data/i18n/{code}-scripts.json (tools/build.py) — руками не править */\n'
          'window.TW_I18N = ' + json.dumps(words, ensure_ascii=False, indent=1) + ';\n')
    out = ROOT / 'data' / 'i18n' / f'{code}-scripts.js'
    if not out.exists() or out.read_text(encoding='utf-8') != js:
        out.write_text(js, encoding='utf-8')


def build_lang(lang: dict, pages) -> Translator:
    code = lang['code']
    words = read_json(f'data/i18n/{code}.json')
    # переводы текстов из панели (tools/build_content.py) — важнее словаря: их правят вместе с русским текстом
    words.update(read_json(f'data/i18n/cms-{code}.json'))
    # текст политики конфиденциальности (tools/build_privacy.py из data/privacy.json)
    words.update(read_json(f'data/i18n/privacy-{code}.json'))
    tr = Translator(words, code)
    out_dir = ROOT / lang['prefix'].rstrip('/')
    out_dir.mkdir(exist_ok=True)
    # названия / подписи / подсказки вещей аренды: русские в разметке → переводы в словарь скриптов
    store = {}
    for src in pages:
        tr.page = src.name
        for _, val in re.findall(r'\s(' + '|'.join(STORE_ATTRS) + r')="([^"]*)"', src.read_text(encoding='utf-8')):
            if CYR.search(val):
                store[html.unescape(val)] = html.unescape(tr.get(val))
    build_scripts_dict(code, store)
    for src in pages:
        out = build_page(src, tr, lang)
        out = add_lang_head(LANG_BLOCK.sub('', out), src.name, lang)
        dst = out_dir / src.name
        if not dst.exists() or dst.read_text(encoding='utf-8') != out:
            dst.write_text(out, encoding='utf-8')
            print(f'страница {code}:', lang['prefix'] + src.name)
    return tr


def sync_lang_detect() -> None:
    """валюта при первом визите по языку (js/lang-detect.js, CUR_DEFAULT) — из реестра языков"""
    f = ROOT / 'js' / 'lang-detect.js'
    s = f.read_text(encoding='utf-8')
    cur = ', '.join(f"{l['code']}: '{l['currency']}'" for l in ENABLED + DISABLED)
    new = re.sub(r"var CUR_DEFAULT = \{[^}]*\};", f'var CUR_DEFAULT = {{ {cur} }};', s, count=1)
    if new != s:
        f.write_text(new, encoding='utf-8')
        print('валюта по языку: js/lang-detect.js')


def main() -> None:
    sync_lang_detect()
    pages = sorted(ROOT.glob('*.html'))
    for src in pages:
        ru = src.read_text(encoding='utf-8')
        ru_new = add_lang_head(ru, src.name, DEFAULT)
        if ru_new != ru:
            src.write_text(ru_new, encoding='utf-8')
    missing = {}
    for lang in OTHERS:
        tr = build_lang(lang, pages)
        if tr.missing:
            missing[lang['code']] = tr.missing
    # выключенный язык: его страниц и клиентского словаря на сайте быть не должно
    for lang in DISABLED:
        d = ROOT / lang['prefix'].rstrip('/')
        if lang['prefix'] and d.is_dir():
            shutil.rmtree(d)
            print(f'язык {lang["code"]} выключен (data/i18n/languages.json): папка {lang["prefix"]} удалена')
        js_dict = ROOT / 'data' / 'i18n' / f'{lang["code"]}-scripts.js'
        if js_dict.exists():
            js_dict.unlink()
            print(f'язык {lang["code"]} выключен: удален {js_dict.relative_to(ROOT)}')
    write_seo_files(pages)
    miss = ROOT / 'data' / 'i18n' / 'missing.txt'
    if missing:
        parts = []
        for code, items in missing.items():
            lines = [f'{k}\n    — {", ".join(sorted(v))}' for k, v in sorted(items.items(), key=lambda kv: sorted(kv[1])[0])]
            parts.append(f'Нет перевода в data/i18n/{code}.json:\n\n' + '\n'.join(lines))
            print(f'нет перевода ({code}): {len(items)} текстов — список в data/i18n/missing.txt')
        miss.write_text('\n\n'.join(parts) + '\n', encoding='utf-8')
    elif miss.exists():
        miss.unlink()


def write_seo_files(pages):
    """robots.txt — для поисковиков (sitemap.xml собирает tools/build_seo.py без noindex-страниц)"""
    robots = ('# собирает tools/build_i18n.py (python3 tools/build.py) — руками не править\n'
              'User-agent: *\n'
              'Disallow: /api/\n'
              'Disallow: /lead.php\n'
              f'\nSitemap: {SITE}sitemap.xml\n')
    f = ROOT / 'robots.txt'
    if not f.exists() or f.read_text(encoding='utf-8') != robots:
        f.write_text(robots, encoding='utf-8')
        print('для поисковиков: robots.txt')


if __name__ == '__main__':
    main()
