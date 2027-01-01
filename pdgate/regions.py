"""Форматы ОАЭ, Турции и СНГ: номера машин, документы, счета, телефоны, даты на английском, адреса без слова «улица».

Список форматов и проверка: python -m bench.regions_probe -v
"""
import re

from . import nearby, said, uae
from .rules import Span

CAR = re.compile(r"(?i)plaka|\bplates?\b|гос\.? ?номер|регистрац\w+ знак|прицеп|тягач|номер\w* (?:авто|машин)|\bмашин\w*|\bавто\b|\bcars?\b|\bvehicle|\btruck|парков|аренд\w+ авто|\bтачк")
NOT_PLATE = set("GB MB KB TB KG MM CM ML KM DB PM AM USD AED EUR TRY KZT UZS RUB GEL AMD AZN BYN USB HD PC PCS SQ FT SQM MIN HRS DAY TL QR ID NO EA CBM TEU HP KW W V X XL XXL S M L".split())
EMIRATE = r"(?:Dubai|DXB|Abu Dhabi|AUH|Sharjah|SHJ|Ajman|AJM|RAK|Ras Al Khaimah|Fujairah|UAQ|Umm Al Quwain|Дуба[йяеи]|Абу[- ]?Даби|Шардж[аеиу]|Аджман[аеу]?|Рас[- ]эль[- ]Хайм[аеы]|Фуджейр[аеы])"
AFTER_NUM = r"(?![\w-]|[.,]\d| ?(?:AED|USD|EUR|дирхам|долл|евро|руб|₽|\$|€|%|тыс|млн|м²|кв\.? ?м|sq|sqft|guests|people|units|pcs|шт|чел|ноч|дн|год|г\.))"
PLATES = [   # (выражение, нужна ли подсказка рядом)
    (re.compile(rf"(?<![\w-]){EMIRATE}[ ,-]{{1,2}}(?:[A-Z]{{1,2}}[ -]?\d{{2,5}}|\d{{1,2}}[ -]\d{{3,5}}){AFTER_NUM}"), False),
    (re.compile(rf"(?<![\w-])[A-Z]{{1,2}}[ -]?\d{{3,5}}{AFTER_NUM}"), True),
    (re.compile(rf"(?<![\w.,-])(?:0[1-9]|[1-7]\d|8[01]) (?P<l>[A-Z]{{1,3}}) \d{{2,4}}(?! [A-Z]{{2}}(?!\w)){AFTER_NUM}"), False),      # 34 LT 708; Армения 36 OU 508
    (re.compile(rf"(?<![\w.,-])(?:8[2-9]|9\d) [A-Z]{{2}} \d{{3}}(?! [A-Z]{{2}}(?!\w)){AFTER_NUM}"), False),      # Армения, 99 EL 912
    (re.compile(rf"(?<![\w-])[A-Z]{{1,2}} \d{{4}} [A-Z]{{2}}{AFTER_NUM}"), True),
    (re.compile(rf"(?<![\w.,-])(?:0[1-9]|[1-7]\d|8[01])(?P<l>[A-Z]{{1,3}})\d{{2,4}}{AFTER_NUM}"), True),
    (re.compile(rf"(?<![\w-])\d{{3}} ?(?P<l>[A-Z]{{2}}) ?\d{{2}}{AFTER_NUM}"), True),
    (re.compile(r"(?<![\w-])\d{2}-[A-Z]{2}-\d{3}(?![\w-])"), False),      # Азербайджан
    (re.compile(r"(?<![\w-])[A-Z] \d{3} [A-Z]{3}(?![\w-])"), False),      # Казахстан, старый
    (re.compile(r"(?<![\w-])(?:[A-Z]{3} ?\d{3}|\d{4} ?[A-Z]{3})(?![\w-])"), True),
]
ID = [   # (выражение с группой a, метка)
    (re.compile(r"(?i)(?:\bt\.? ?c\.?(?: ?kimlik)?|kimlik|кимлик\w*|\bткн\b)[^\d\n]{0,15}(?P<a>\d{11})(?!\d)"), "ПАСПОРТ"),
    (re.compile(r"(?i)(?:\bvergi|\bvkn\b|\bv[öo]en\b|\bвоен\b|\bвёен\b)[^\d\n]{0,14}(?P<a>\d{10})(?!\d)"), "ИНН"),
    (re.compile(r"(?i)(?:\btrn\b|\bvat\b|tax reg\w*)[^\d\n]{0,14}(?P<a>\d{15})(?!\d)"), "РЕГНОМЕР"),
    (re.compile(r"(?<!\d)(?P<a>100\d{12})(?!\d)"), "РЕГНОМЕР"),
    (re.compile(r"(?<![\w-])(?P<a>[IVX]{1,3}-[A-ZА-ЯЁŞ]{2} ?(?:№|N|No)? ?\d{6})(?!\d)"), "ПАСПОРТ"),      # Туркменистан
    (re.compile(r"(?i)(?:\bid[ -]?(?:карт\w*|card)|соц\w*[ -]?карт\w*|\bнзоу\b|social (?:card|security))[^\d\n]{0,8}(?P<a>\d{8,11})(?!\d)"), "ПАСПОРТ"),
    (re.compile(r"(?<![\w-])(?P<a>\d{2}[A-Z]{2}\d{5})(?![\w-])"), "ПАСПОРТ"),      # Грузия
    (re.compile(r"(?i:\bfin\b|\bфин\b)(?i:[- ]?(?:код|kod|code))?[ :№]{0,3}(?P<a>(?=[A-Z\d]*\d)(?=[A-Z\d]*[A-Z])[A-Z\d]{7})(?!\w)"), "ПАСПОРТ"),
    (re.compile(r"(?<!\w)(?P<a>AZE ?\d{8})(?!\d)"), "ПАСПОРТ"),
    (re.compile(r"(?i)\bpass(?:port|\.)?(?: ?(?:no|number|n|#|№)\.?)?[ :]{1,3}(?P<a>\d{8,9})(?!\d)"), "ПАСПОРТ"),
    (re.compile(r"(?i)\bmakani[^\d\n]{0,8}(?P<a>\d{5} ?\d{5})(?!\d)"), "АДРЕС"),
    (re.compile(r"(?i)\b(?:dewa|sewa|addc|fewa|ejari|etisalat|empower)\b[^\d\n]{0,20}(?P<a>\d{8,14})(?!\d)"), "СЧЕТ"),
]
ID_COL = re.compile(r"(?i)паспорт|passport|документ|удостоверен|personal[ _](?:no|number|id)|личн\w+ (?:номер|код)|\bид\b|\bid\b|kimlik|\bпин\b|\bfin\b")
ID_CELL = re.compile(r"\d{2}[A-Z]{2}\d{5}|[A-Z]{1,3} ?\d{6,9}[A-Z]?|\d{9,11}|(?=.*\d.*\d)[A-Z][A-Z\d]{7,8}")
IBAN = re.compile(r"(?<!\w)(?:KZ|GE|AZ|BY|MD|TR|AE)\d{2}(?: ?[A-Z\d]){16,24}(?!\w)")
IBAN_LEN = {"KZ": 20, "GE": 22, "AZ": 28, "BY": 28, "MD": 24, "TR": 26, "AE": 23}
PHONES = re.compile(r"(?<![\d\w+.,-])(?:9715\d{8}|00971[ -]?\d(?:[ -]?\d){7,8}|905\d{9}|0?5\d{2} \d{3} \d{2} \d{2}|05\d{9}|9945\d{8}|9955\d{8})(?![\d\w-])")
MON = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
DAY = re.compile(rf"(?i)(?<![\w-])(?:\d{{1,2}}(?:st|nd|rd|th)?[ -](?:of )?{MON},?[ -](?P<y1>\d{{4}})|{MON} \d{{1,2}}(?:st|nd|rd|th)?,? (?P<y2>\d{{4}})|(?P<y3>\d{{4}})-\d{{2}}-\d{{2}})(?![\w-])")
BORN = re.compile(r"(?i)birth|\bborn\b|\bd\.?o\.?b\b|рожд|родил|\bд\.? ?р\b|do[gğ]um")

# --- Турция и адреса латиницей ----------------------------------------------
TW = r"[A-ZÇĞİÖŞÜ\d][\wçğıöşüâ.]*"
TR_KEY = r"(?:Mah(?:allesi|\.)?|Cad(?:desi|\.)?|Cd\.|Sok(?:a[kğ][ıi]?|\.)?|Sk\.|Bulvar[ıi]|Blv\.?|Cadde|Sokak|Bulvar|Sitesi|Apt\.|Apartman[ıi])"
TR_TAIL = rf"(?:(?:No|Nu|D|Daire|Kat|K|Blok|İç Kapı No)[:. ]{{1,2}}\d{{1,4}}[A-Z]?(?:/(?:\d{{1,4}}|[A-Z](?!\w)))?|\d{{1,4}}[A-Z]?(?:/(?:\d{{1,4}}|[A-Z](?!\w)))?(?![\w:])|{TW} Blok|{TW} (?:Residence|Rezidans|Plaza|Sitesi) (?:[A-Z]-)?\d{{1,4}}|{TW}(?: ?/ ?{TW})?(?: {TW}(?: ?/ ?{TW})?)?)"
ADDR_TR = re.compile(rf"(?<![\w-])(?:{TW}, )?(?:{TW} ){{1,3}}{TR_KEY}(?![\w])(?:[, ]{{1,2}}(?:(?:{TW} ){{1,3}}{TR_KEY}(?!\w)|{TR_TAIL})){{0,7}}")
ADDR_TRANSLIT = re.compile(r"(?<![\w-])(?:(?:ul|ulitsa|ulica|pr|prospekt|per|pereulok|bul|sh|nab)\.? [A-Z][\w'’-]+(?: [A-Z][\w'’-]+){0,2}|(?:[A-Z][\w'’-]+ ){1,2}(?:ul|pr|per|nab|sh)\.),? (?:d\.? ?)?\d{1,4}[A-Za-z]?(?:[/-]\d{1,4})?(?:, (?:kv|apt|k|korp|of)\.? ?\d{1,4}){0,2}(?:, (?:St\.? )?[A-Z][\w-]+(?: \d{5,6})?)?")
MASSIV = re.compile(r"(?:[А-ЯЁ][а-яё]+, )?(?:(?:массив|м-в|жилмассив|ж/м) )?[А-ЯЁ][а-яё]+(?:-\d{1,2})?,? (?:\d{1,2}(?:-й)? (?:квартал|кв-л|мкр\.?)|квартал \d{1,2}),? (?:дом |д\. ?)?\d{1,3}[а-яА-Я]?(?:[/-]\d{1,4})?(?:,? (?:кв\.?|квартира) ?\d{1,4})?")
CITY = re.compile(r"(?:Дубай|Абу-Даби|Шарджа|Стамбул|Анталья|Анталия|Аланья|Алания|Мерсин|Измир|Анкара|Бодрум|Кемер|Белек|Фетхие|Ташкент|Самарканд|Бухара|Наманган|Андижан|Фергана|Нукус|Алматы|Алма-Ата|Астана|Шымкент|Караганда|Актау|Атырау|Бишкек|Ош|Каракол|Душанбе|Худжанд|Ашхабад|Ереван|Гюмри|Ванадзор|Тбилиси|Батуми|Кутаиси|Рустави|Баку|Гянджа|Сумгаит|Минск|Гомель|Брест|Гродно|Витебск|Могил[её]в|Кишин[её]в|Бельцы|Тирасполь)")


def tc_ok(d):
    """Контрольные цифры турецкого личного номера."""
    x = [int(c) for c in d]
    return d[0] != "0" and (sum(x[0:9:2]) * 7 - sum(x[1:8:2])) % 10 == x[9] and sum(x[:10]) % 10 == x[10]


def find(text, hint_at, seg_start):
    out = []
    add = lambda a, b, t, p: out.append(Span(a, b, t, p, False))
    for rx, need in PLATES:
        for m in rx.finditer(text):
            if "l" in m.re.groupindex and m["l"] in NOT_PLATE and not CAR.search(text[max(0, m.start() - 25):m.start()] + " " + hint_at(m.start())):
                continue
            if need and not (CAR.search(text[max(0, m.start() - 25):m.start()]) or CAR.search(hint_at(m.start()))):
                continue
            add(m.start(), m.end(), "ГОСНОМЕР", 62 if need else 80)
    for rx, t in ID:
        for m in rx.finditer(text):
            add(m.start("a"), m.end("a"), t, 92)
    for m in re.finditer(r"(?<![\d\w-])[1-69]\d{10}(?![\d\w-])", text):
        if tc_ok(m[0]):
            add(m.start(), m.end(), "ПАСПОРТ", 70)
    for m in IBAN.finditer(text):
        if len(m[0].replace(" ", "")) == IBAN_LEN[m[0][:2]]:
            add(m.start(), m.end(), "СЧЕТ", 94)
    for m in PHONES.finditer(text):
        add(m.start(), m.end(), "ТЕЛЕФОН", 84)
    for m in re.finditer(r"(?m)^[^\n]{7,14}$", text):
        if ID_COL.search(hint_at(m.start())) and seg_start(m.start()) == m.start() and ID_CELL.fullmatch(m[0].strip()):
            add(m.start(), m.end(), "ПАСПОРТ", 86)
    for m in DAY.finditer(text):
        h, year = hint_at(m.start()), int(m["y1"] or m["y2"] or m["y3"])
        alone = seg_start(m.start()) == m.start() and h
        if BORN.search(text[max(0, m.start() - 25):m.start()]) or BORN.search(h) or alone and 1930 <= year <= 2009:
            add(m.start(), m.end(), "ДАТА_РОЖД", 79)
    out += uae.find(text) + nearby.find(text, hint_at, seg_start) + said.find(text)
    for rx in (ADDR_TR, ADDR_TRANSLIT, MASSIV):
        for m in rx.finditer(text):
            if re.search(r"\d", m[0]):
                add(m.start(), m.start() + len(m[0].rstrip(" ,.")), "АДРЕС", 72)
    return out
