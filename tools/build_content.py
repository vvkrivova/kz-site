"""
Tian Way — тексты из панели (Pages CMS) на страницы. Запускается из tools/build.py, руками не нужно.

1. Помеченные места страниц. В разметке у элемента стоит data-cms="файл:путь" — например
   data-cms="home:hero.title" (data/home.json → hero → title) или data-cms="rent:cars.forland-s1.about"
   (data/rent.json → cars → автодом с id forland-s1 → about). Сборка ставит туда текст из файла.
   Список: data-cms-list="rent:cars.forland-s1.sections.0.items" — пункты <li> из списка {text, text_en}.
   В файле текст хранится обычным текстом: перенос строки — новая строка (на странице <br>),
   неразрывный пробел — символ U+00A0 (на странице &nbsp;). Других тегов в этих местах нет.
2. Английский текст лежит рядом с русским (поле с окончанием _en). Сборка собирает пары
   «русский → английский» в data/i18n/cms-en.json — английская сборка (build_en.py) берет их раньше словаря en.json.
   Пустое английское поле — на английской странице будет русский текст (и строка в data/i18n/missing.txt).
   Так же — туры (data/tours.json, поля *_en; страницы собирает build_tours.py) и надписи услуг аренды
   (price_text_en / label_en / note_en в data/rent.json): пары берутся из тех же кусков HTML на двух языках.
3. Отзывы и маршруты главной: data/reviews.json и data/routes.json → data/reviews.js, data/reviews.en.js,
   data/routes.js, data/routes.en.js (их читает js/home.js; руками не править).
"""
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = {'home': 'data/home.json', 'rent': 'data/rent.json'}
PAGES = ('index.html', 'rent.html')
SLOT = re.compile(r'<(h1|h2|h3|p|span)\b([^>]*?\sdata-cms="([^"]+)"[^>]*)>(.*?)</\1>', re.S)
LIST = re.compile(r'(<ul\b[^>]*?\sdata-cms-list="([^"]+)"[^>]*>)(\s*)(.*?)(\s*)</ul>', re.S)
NBSP = '\u00a0'


def to_text(s: str) -> str:
    """HTML места на странице → текст для панели (только <br> и &nbsp;)"""
    s = re.sub(r'[ \t\r\n]*<br\s*/?>[ \t\r\n]*', '\x00', s)
    if re.search(r'<[a-zA-Z/]', s):
        raise ValueError(f'в тексте есть теги: {s[:80]}')
    s = html.unescape(s.replace('&nbsp;', NBSP))
    s = re.sub(r'[ \t\r\n]+', ' ', s).strip(' ')
    return s.replace('\x00', '\n')


def to_html(s: str) -> str:
    """текст из панели → HTML: переносы строк → « <br>», неразрывные пробелы → &nbsp;"""
    s = (s or '').replace('\r\n', '\n').strip()
    s = html.escape(s, quote=False).replace(NBSP, '&nbsp;')
    s = re.sub(r'[ \t]*\n[ \t]*', '\n', s)
    # пробел перед <br> нужен: на телефоне часть переносов скрыта (br { display: none }), и без него слова слипнутся
    return re.sub(r'\n+', lambda m: ' ' + '<br>' * len(m.group(0)), s)


def norm(s: str) -> str:
    return re.sub(r'\s+', ' ', s).strip()


def resolve(data, path: str):
    """путь «cars.forland-s1.sections.0.title»: в списках ищем элемент по id или по номеру"""
    *where, field = path.split('.')
    node = data
    for seg in where:
        if isinstance(node, list):
            found = next((x for x in node if isinstance(x, dict) and x.get('id') == seg), None)
            if found is None and seg.isdigit() and int(seg) < len(node):
                found = node[int(seg)]
            node = found
        else:
            node = node.get(seg) if isinstance(node, dict) else None
        if node is None:
            raise KeyError(path)
    return node, field


sys.path.insert(0, str(ROOT / 'tools'))
from langs import ALL  # noqa: E402
LANGS = ALL[1:]   # все языки, кроме русского (и выключенные — их тексты в панели тоже собираются)


class Pairs:
    def __init__(self):
        self.map = {}

    def add(self, ru_html: str, en_text):
        if en_text and en_text.strip():
            self.map.setdefault(norm(ru_html), to_html(en_text))

    def add_html(self, ru_html: str, en_html: str):
        """готовые куски HTML: пара, только если перевод есть и отличается от русского"""
        if en_html and en_html.strip() and norm(en_html) != norm(ru_html):
            self.map.setdefault(norm(ru_html), en_html.strip())

    def add_fragment(self, ru_frag: str, en_frag: str, where: str):
        """два одинаково устроенных куска страницы (русский и английский): пары текстов и подписей по порядку"""
        ru_u, ru_a = pieces(ru_frag)
        en_u, en_a = pieces(en_frag)
        if len(ru_u) != len(en_u) or len(ru_a) != len(en_a):
            print(f'build_content: {where} — русский и английский устроены по-разному, перевод взят из словаря')
            return
        for r, e in [*zip(ru_u, en_u), *zip(ru_a, en_a)]:
            if CYR.search(r):
                self.add_html(r, e)


CYR = re.compile('[А-Яа-яЁё]')
TOKEN = re.compile(r'<!--.*?-->|<[^>]+>|[^<]+', re.S)
INLINE = {'b', 'i', 'em', 'strong', 'br', 'small', 'sup', 'sub', 'nobr', 'wbr'}
TEXT_ATTRS = re.compile(r'\s(alt|title|aria-label|placeholder|content|data-title|data-tip|data-label|data-note|data-pick)="([^"]*)"')


def pieces(frag: str):
    """куски текста (вместе со строчными тегами) и значения подписей-атрибутов — как их видит build_en.py"""
    units, attrs, buf = [], [], []

    def flush():
        raw = ''.join(buf).strip()
        buf.clear()
        if re.sub(r'<[^>]+>', '', raw).strip():
            units.append(raw)

    for t in TOKEN.findall(frag):
        m = re.match(r'^<(/?)([a-zA-Z][\w-]*)', t)
        if m and m.group(2).lower() in INLINE:
            buf.append(t)
        elif m or t.startswith('<'):
            flush()
            attrs += [v for _, v in TEXT_ATTRS.findall(t) if v.strip()]
        else:
            buf.append(t)
    flush()
    return units, attrs


def en_html(text: str) -> str:
    """английский текст из панели → HTML с &nbsp; вместо символа неразрывного пробела"""
    return (text or '').replace(NBSP, '&nbsp;')


def tour_pairs(pairs: Pairs, code: str = 'en') -> None:
    """туры: страницы собирает build_tours.py — повторяем те же куски на русском и на языке code (поля *_<code>)"""
    sys.path.insert(0, str(ROOT / 'tools'))
    import build_tours as bt
    esc = lambda t: html.escape(t or '', quote=False)
    tours = json.loads((ROOT / 'data' / 'tours.json').read_text(encoding='utf-8'))['tours']
    for p in tours:
        en = lambda k: (p.get(f'{k}_{code}') or '').strip()
        if en('name') and p.get('name'):
            pairs.add_html(esc(p['name']) + ' — Tian Way', en_html(esc(en('name'))) + ' — Tian Way')
        if en('description') and p.get('description'):
            pairs.add_html(html.escape(p['description']), en_html(html.escape(en('description'))))
        if en('title') and p.get('title'):
            pairs.add_html(esc(p['title']).replace('\n', '<br>'), en_html(esc(en('title')).replace('\n', '<br>')))
        for k in ('lead', 'days_label'):
            if en(k) and p.get(k):
                pairs.add_html(esc(p[k]), en_html(esc(en(k))))
        for n, d in enumerate(p.get('days') or [], 1):
            d_en = {**d, **{k: d.get(f'{k}_{code}') or d.get(k) or '' for k in ('title', 'alt', 'text')}}
            pairs.add_fragment(bt.day_card(n, d), en_html(bt.day_card(n, d_en)), f'{p["page"]}, день {n}')


def rent_pairs(pairs: Pairs, rent: dict, code: str = 'en') -> None:
    """надписи услуг аренды: текст вместо цены, подпись в итоге и подсказка (build_rent.py)"""
    sys.path.insert(0, str(ROOT / 'tools'))
    import build_rent
    import build_i18n as build_en
    for it in [*rent.get('gear', []), *rent.get('services', [])]:
        if it.get('price_text') and it.get(f'price_text_{code}'):
            ru = build_rent.typo(it['price_text'])
            if not build_en.Translator.price(norm(ru), code):  # «от 50 $» переводится само
                pairs.add_html(ru, en_html(html.escape(it[f'price_text_{code}'].strip(), quote=False)))
        for k in ('label', 'note'):
            if it.get(k) and it.get(f'{k}_{code}') and not build_en.Translator.price(norm(it[k]), code):
                pairs.add_html(html.escape(it[k]), en_html(html.escape(it[f'{k}_{code}'].strip())))


def fill_pages(data: dict, pairs: dict) -> None:
    """pairs — {код языка: Pairs}: тексты из панели ставятся в русские страницы, переводы (поля *_<код>) — в пары"""
    for name in PAGES:
        page = ROOT / name
        s = page.read_text(encoding='utf-8')

        def slot(m):
            tag, attrs, ref, _ = m.groups()
            src, path = ref.split(':', 1)
            node, field = resolve(data[src], path)
            ru = to_html(node.get(field, ''))
            if not ru:
                sys.exit(f'{name}: пустой текст {ref} — заполните его в панели')
            for code, pr in pairs.items():
                pr.add(ru, node.get(f'{field}_{code}'))
            return f'<{tag}{attrs}>{ru}</{tag}>'

        def lst(m):
            head, ref, lead, _, tail = m.groups()
            src, path = ref.split(':', 1)
            node, field = resolve(data[src], path)
            items = [it for it in node.get(field) or [] if (it.get('text') or '').strip()]
            lis = []
            for it in items:
                ru = to_html(it['text'])
                for code, pr in pairs.items():
                    pr.add(ru, it.get(f'text_{code}'))
                lis.append(f'<li>{ru}</li>')
            return f'{head}{lead}{"".join(lis)}{tail}</ul>'

        new = LIST.sub(lst, SLOT.sub(slot, s))
        if new != s:
            page.write_text(new, encoding='utf-8')
            print('тексты из панели обновлены:', name)


def js_string(s: str) -> str:
    return "'" + (s or '').replace('\\', '\\\\').replace("'", "\\'").replace('\n', '\\n').replace(NBSP, '\\u00a0') + "'"


def write_js(rel: str, header: str, var: str, items: list, keys: list, lang: str) -> None:
    rows = []
    for it in items:
        lines = []
        for k in keys:
            # другой язык: поле _<код>, а если оно пустое — русский текст; pics / page / path — служебные, общие
            v = (it.get(f'{k}_{lang}') or it.get(k)) if lang != 'ru' and k not in ('pics', 'page', 'path') else it.get(k)
            lines.append(f'    {k}: {js_string(str(v if v is not None else ""))},')
        rows.append('  {\n' + '\n'.join(lines) + '\n  },')
    out = ROOT / rel
    text = header + f'window.{var} = [\n' + '\n'.join(rows) + '\n];\n'
    if not out.exists() or out.read_text(encoding='utf-8') != text:
        out.write_text(text, encoding='utf-8')
        print('собран', rel)


def header(title: str, src: str) -> str:
    return ('/* =========================================================\n'
            f'   Tian Way — {title}\n'
            f'   ФАЙЛ СОБИРАЕТСЯ САМ из {src} (tools/build_content.py) — руками не править,\n'
            '   тексты меняют в панели (Pages CMS) или в этом JSON-файле.\n'
            '   ========================================================= */\n')


def build_lists() -> None:
    rv = json.loads((ROOT / 'data' / 'reviews.json').read_text(encoding='utf-8'))['reviews']
    keys = ['name', 'trip', 'days', 'text', 'pics']
    write_js('data/reviews.js', header('ОТЗЫВЫ на главной («Уже ездили с Tian Way»)', 'data/reviews.json'), 'TW_REVIEWS', rv, keys, 'ru')
    for l in LANGS:
        write_js(f'data/reviews.{l["code"]}.js', header(f'ОТЗЫВЫ на главной, {l["name_ru"][:-2] + "ая"} версия', 'data/reviews.json'), 'TW_REVIEWS', rv, keys, l['code'])
    ro = json.loads((ROOT / 'data' / 'routes.json').read_text(encoding='utf-8'))['routes']
    keys = ['title', 'desc', 'days', 'fun', 'food', 'season', 'who', 'page', 'path']
    write_js('data/routes.js', header('МАРШРУТЫ на главной («Куда на автодоме реально проехать»)', 'data/routes.json'), 'TW_ROUTES', ro, keys, 'ru')
    for l in LANGS:
        write_js(f'data/routes.{l["code"]}.js', header(f'МАРШРУТЫ на главной, {l["name_ru"][:-2] + "ая"} версия', 'data/routes.json'), 'TW_ROUTES', ro, keys, l['code'])


def main() -> None:
    data = {k: json.loads((ROOT / v).read_text(encoding='utf-8')) for k, v in SOURCES.items()}
    pairs = {l['code']: Pairs() for l in LANGS}
    fill_pages(data, pairs)
    site = json.loads((ROOT / 'data' / 'site.json').read_text(encoding='utf-8'))
    for code, pr in pairs.items():
        tour_pairs(pr, code)
        rent_pairs(pr, data['rent'], code)
        # подпись в подвале: перевод — из поля copyright_<код> (data/site.json, панель «Контакты»)
        if site.get('copyright'):
            pr.add(html.escape(str(site['copyright']), quote=False), site.get(f'copyright_{code}'))
        out = ROOT / 'data' / 'i18n' / f'cms-{code}.json'
        text = json.dumps({'_readme': 'Собирается сам (tools/build_content.py): переводы текстов из панели. Руками не править.',
                           **pr.map}, ensure_ascii=False, indent=2) + '\n'
        if not out.exists() or out.read_text(encoding='utf-8') != text:
            out.write_text(text, encoding='utf-8')
            print(f'переводы из панели: data/i18n/cms-{code}.json')
    build_lists()


if __name__ == '__main__':
    main()
