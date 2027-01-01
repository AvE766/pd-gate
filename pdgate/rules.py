"""Слой 1: регулярные выражения и контрольные суммы. Облачных вызовов нет.

Файл не импортирует соседние модули: защитный хук загружает его отдельно, и с лишним импортом молча перестаёт работать.
"""
import re
from bisect import bisect_right
from dataclasses import dataclass


@dataclass
class Span:
    start: int
    stop: int
    type: str
    prio: int          # больше = важнее при пересечении
    sure: bool = True  # False -> попадёт в отчёт «сомнительное»


def carve(text, spans, a, b):
    """Освободить место [a, b): от задетых кусков остаются края, они по-прежнему спрятаны."""
    out = []
    for s in spans:
        if s.stop <= a or b <= s.start:
            out.append(s)
            continue
        for x, y in ((s.start, a), (b, s.stop)):
            while x < y and not text[x].isalnum():
                x += 1
            while y > x and not text[y - 1].isalnum():
                y -= 1
            if x < y:
                out.append(Span(x, y, s.type, s.prio, s.sure))
    return out


def digits(s):
    return re.sub(r"\D", "", s)


def inn_ok(d):
    def c(ws):
        return sum(int(a) * w for a, w in zip(d, ws)) % 11 % 10
    if len(d) == 10:
        return d[:2] != "00" and c((2, 4, 10, 3, 5, 9, 4, 6, 8)) == int(d[9])
    if len(d) == 12:
        return (d != "0" * 12
                and c((7, 2, 4, 10, 3, 5, 9, 4, 6, 8)) == int(d[10])
                and c((3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8)) == int(d[11]))
    return False


def ogrn_ok(d):
    if len(d) == 13:
        return d[0] in "15" and int(d[:12]) % 11 % 10 == int(d[12])
    if len(d) == 15:
        return d[0] == "3" and int(d[:14]) % 13 % 10 == int(d[14])
    return False


def snils_ok(d):
    if len(d) != 11 or d == "0" * 11:
        return False
    s = sum(int(a) * (9 - i) for i, a in enumerate(d[:9])) % 101
    return (0 if s == 100 else s) == int(d[9:])


def luhn_ok(d):
    if not 13 <= len(d) <= 19 or len(set(d)) == 1:
        return False
    t = 0
    for i, ch in enumerate(reversed(d)):
        n = int(ch)
        if i % 2:
            n = n * 2 - 9 if n > 4 else n * 2
        t += n
    return t % 10 == 0


SP = r"[ \t\u00a0\u202f]"
DASH = r"[-\u2010-\u2015\u2212]"
SEP = rf"(?:{SP}|{DASH}|[.()])"

EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+", re.U)
# почта с лишним пробелом: «ivan.petrov 12@mail.ru» не трогаем, «ivan.petrov12 @mail.ru» и «ivan.petrov12@ mail.ru» берём целиком
EMAIL_GAP = re.compile(r"(?<![\w.+-])(?:[A-Za-z\d][A-Za-z\d._+-]{2,}|(?=[\w+-]*[._\d])[А-Яа-яЁёA-Za-z\d][А-Яа-яЁёA-Za-z\d._+-]{2,})(?:[ \u00a0]{1,2}@[ \u00a0]{0,2}|@[ \u00a0]{1,2})[A-Za-z\d-]+(?:\.[A-Za-z\d-]+)*\.(?:ru|com|net|org|su|by|kz|ua|info|biz|io|me|example|test)\b", re.I)
EMAIL_WORDS = re.compile(
    r"\b(?:[A-Za-z0-9_-]+\s(?:точка|тире|дефис)\s)*[A-Za-z0-9._-]{2,}\s?(?:\(at\)|\[at\]|\bсобака\b)\s?[A-Za-z0-9-]+\s?(?:\.|\(dot\)|\bточка\b)\s?[A-Za-z]{2,6}\b", re.I)
LINK = re.compile(
    r"(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me|vk\.com|vk\.ru|instagram\.com|wa\.me|ok\.ru|facebook\.com|linkedin\.com/in|github\.com)/[\w.+/@-]*\w", re.I)
HANDLE = re.compile(r"(?<![\w@./])@[A-Za-z][A-Za-z0-9_.]{2,30}[A-Za-z0-9_]")

PHONE = re.compile(rf"(?<![\d\w+])(?:\+{SP}?7|[78]){SEP}{{0,3}}[34589]\d{{2}}(?:{SEP}{{0,3}}\d){{7}}(?!\d)")
PHONE10 = re.compile(rf"(?<![\d\w+.,])\(?[3489]\d{{2}}\)?{SEP}{{1,2}}\d{{3}}{SEP}?\d{{2}}{SEP}?\d{{2}}(?!\d)")
PHONE_BARE = re.compile(r"(?<![\d\w+.,])9\d{9}(?![\d\w])")
PHONE_KZ = re.compile(rf"(?<![\d\w+.,-])(?:\+{SP}?7|[78]){SEP}{{0,2}}7[0-7]\d(?:{SEP}{{0,2}}\d){{7}}(?!\d)")
PHONE_INT = re.compile(rf"(?<![\d\w])\+(?!7)\d{{1,3}}(?:{SEP}{{0,2}}\d){{7,11}}(?!\d)")
PHONE_CITY = re.compile(rf"(?<![\d\w])\(\d{{3,5}}\){SP}?\d{{1,3}}{DASH}?\d{{2}}{DASH}?\d{{2}}(?!\d)")
PHONE_WRAP = re.compile(rf"(?<![\d\w+])(?:\+?7|8){SP}?9\d{{2}}[ \t]*\r?\n[ \t]*\d{{3}}{SEP}?\d{{2}}{SEP}?\d{{2}}(?!\d)")
PHONE_CIS = re.compile(rf"(?<![\d\w+.,-])(?:99[2-68]|37[0-7]|38[0-2]){SEP}{{0,2}}\d{{2}}(?:{SEP}{{0,2}}\d){{6,7}}(?![\d\w])")   # 998 93 318 45 07
PHONE_BY = re.compile(rf"(?<![\d\w+.,-])8{SEP}{{0,2}}0(?:17|25|29|33|44){SEP}{{0,2}}\d(?:{SEP}{{0,2}}\d){{6}}(?!\d)")
PHONE_KG = re.compile(rf"(?<![\d\w+.,-])0[2357]\d{{2}}{SEP}{{1,2}}\d{{2}}{SEP}?\d{{2}}{SEP}?\d{{2}}(?!\d)")
PHONE_0 = re.compile(rf"(?<![\d\w+.,/-])0(?!0|\d-\d\d-\d{{4}})(?=(?:(?:{SP}|{DASH})?\d){{8,9}}(?!(?:{SP}|{DASH})?\d))\d{{0,3}}(?:{SP}|{DASH})\d{{1,3}}(?:(?:{SP}|{DASH})?\d{{1,3}}){{1,4}}(?![\d\w]|[.,]\d)")   # 060 112 934, 0 230 2 41 17, 050 214 87 63: свой код страны не назван
PHONE_ODD = re.compile(rf"(?<![\d\w+.,-])9\d{{2}}(?:{SP}|{DASH}){{1,2}}\d(?:(?:{SP}|{DASH})?\d){{6}}(?![\d\w])")   # 911 7 40 62 18
PHONE_9 = re.compile(rf"(?<![\d\w+.,-])\d{{2,3}}{SEP}\d{{2,3}}{SEP}\d{{2}}{SEP}\d{{2}}(?!\d|\w|\.\d)")   # 29 826 03 51: номер без кода страны
PHONE_LOCAL = re.compile(rf"(?<![\d\w-])(?<!\d[ \u00a0-])\d{{2,3}}{DASH}\d{{2}}{DASH}\d{{2}}(?![\d-])")

NUM = re.compile(rf"(?<![\d\w])\d(?:(?:{SP}|{DASH})?\d){{8,22}}(?![\d\w])")
SNILS_F = re.compile(rf"(?<!\d)\d{{3}}{DASH}\d{{3}}{DASH}\d{{3}}(?:{SP}|{DASH})?\d{{2}}(?!\d)")
CARD_F = re.compile(rf"(?<!\d)(?:[2-6]\d{{3}}|9112|860\d|9860)(?:(?:{SP}|{DASH})\d{{4}}){{3}}(?!\d)")
PASS_F = re.compile(
    rf"(?<![\d\w])(?:\d{{2}}{SP}\d{{2}}{SP}?(?:№|N|номер)?{SP}?\d{{6}}|\d{{4}}{SP}(?:№|N|номер)?{SP}?\d{{6}})(?!\d)")
PASS_CTX = re.compile(
    rf"(?<!\d)\d{{2}}{SP}?\d{{2}}[ \t\u00a0,;]*(?:№|N|номер|ном\.?)?[ \t\u00a0:]*\d{{6}}(?!\d)", re.I)
PASS_INT = re.compile(rf"(?<!\d)\d{{2}}{SP}?(?:№|N)?{SP}?\d{{7}}(?!\d)")
DEPT = re.compile(rf"(?<!\d)\d{{3}}{DASH}\d{{3}}(?![\d-])")
VIN = re.compile(r"\b(?=[A-HJ-NPR-Z0-9]*\d)(?=[A-HJ-NPR-Z0-9]*[A-Z])[A-HJ-NPR-Z0-9]{17}\b")
PL = "АВЕКМНОРСТУХABEKMHOPCTYXавекмнорстухabekmhopctyx"
PLATE = re.compile(rf"(?<![\w])[{PL}]{SP}?\d{{3}}{SP}?[{PL}]{{2}}{SP}?\d{{2,3}}(?![\w])")
PLATE_S = re.compile(rf"(?<![\w])[{PL}]\d{{3}}[{PL}]{{2}}(?![\w])")

MONTH = r"(?:январ|феврал|март|апрел|ма[йя]|июн|июл|август|сентябр|октябр|ноябр|декабр)[а-я]*"
DATE = re.compile(
    rf"(?<!\d)(?:[«\"]\d{{1,2}}[»\"]{SP}{MONTH}{SP}(?:19|20)\d{{2}}|\d{{1,2}}[./-]\d{{1,2}}[./-](?:19|20)?\d{{2}}|\d{{2}} / \d{{2}} / (?:19|20)\d{{2}}|(?:19|20)\d{{2}}-\d{{2}}-\d{{2}}"
    rf"|\d{{1,2}}{SP}{MONTH}(?:{SP}(?:19|20)\d{{2}}(?:{SP}года)?)?)(?!\d)", re.I)
YEAR_GR = re.compile(rf"(?<!\d)(?:19|20)\d{{2}}(?={SP}?(?:г\.?{SP}?р\.?|года рождения|г\. рождения))", re.I)

CTX = {
    "ИНН": re.compile(r"\bинн\b|\bунп\b|\bиин\b|\bбин\b|(?:\b|_)inn\b", re.I),
    "ОГРН": re.compile(r"\bогрн", re.I),
    "СНИЛС": re.compile(r"\bснилс", re.I),
    "ТЕЛЕФОН": re.compile(r"\b(?:тел|телефон\w*|моб\w*|сот\w*|mobile|whatsapp|ватсап\w*|вотсап\w*|(?:по|пере)?звон\w*|набер\w*|городск\w*|домашн\w*|раб|рабоч\w*|phone|номер\w* для связи|контакт\w*)\b", re.I),
    "ПАСПОРТ": re.compile(r"паспорт|passport|серия|водительск|\bв/у\b|\bву\b|удостоверени", re.I),
    "ПОЛИС": re.compile(r"\bполис|\bомс\b", re.I),
    "ДР": re.compile(r"\bд/р\b|рожд|родил|\bд\.?\s?р\.?(?![а-я])|именинни|birth|\bdob\b|\bborn\b", re.I),
    "АВТО": re.compile(r"гос\.?\s?номер|госномер|\bг/н\b|\bномер\w*\b|\bавто|машин", re.I),
}


def ctx(text, i, key, back=45, hint=""):
    """Есть ли слово-подсказка перед позицией i или в заголовке колонки."""
    return bool(CTX[key].search(text[max(0, i - back):i]) or (hint and CTX[key].search(hint)))


def last_ctx(text, i, keys, back=45, hint=""):
    """Ближайшая слева подсказка из списка: спасает строки вида «ИНН …, СНИЛС …, тел. …»."""
    best, pos = None, -1
    win = text[max(0, i - back):i]
    for k in keys:
        for m in CTX[k].finditer(win):
            if m.start() > pos:
                best, pos = k, m.start()
    if best:
        return best
    return next((k for k in keys if hint and CTX[k].search(hint)), None)


UNITS = {w: n for n, w in enumerate(
    "ноль один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать тринадцать "
    "четырнадцать пятнадцать шестнадцать семнадцать восемнадцать девятнадцать".split())}
UNITS["нуль"] = 0
TENS = {w: (i + 2) * 10 for i, w in enumerate(
    "двадцать тридцать сорок пятьдесят шестьдесят семьдесят восемьдесят девяносто".split())}
HUND = {w: (i + 1) * 100 for i, w in enumerate(
    "сто двести триста четыреста пятьсот шестьсот семьсот восемьсот девятьсот".split())}
NUMW = "|".join(sorted([*UNITS, *TENS, *HUND], key=len, reverse=True))
NUMRUN = re.compile(rf"\b(?:плюс[ ,]+)?(?:{NUMW})(?:[ ,\-]+(?:{NUMW}))+\b", re.I)


NW = rf"(?:{NUMW})(?:{{0}}(?:{NUMW})){{{{0,3}}}}".format("[ ]")
ORDW = r"(?:перв|втор|трет|четв[её]рт|пят|шест|седьм|восьм|девят|десят|одиннадцат|двенадцат|тринадцат|четырнадцат|пятнадцат|шестнадцат|семнадцат|восемнадцат|девятнадцат|двадцат|тридцат|сороков|пятидесят|шестидесят|семидесят|восьмидесят|девяност)(?:ого|ьего|ое|ье|ый|ой)"
DATE_W = re.compile(rf"\b(?:(?:двадцать|тридцать) )?{ORDW} (?:январ|феврал|март|апрел|ма[йя]|июн|июл|август|сентябр|октябр|ноябр|декабр)[а-я]*(?: (?:(?:тысяча девятьсот|две тысячи) )?(?:(?:двадцать|тридцать|сорок|пятьдесят|шестьдесят|семьдесят|восемьдесят|девяносто) )?{ORDW}(?: года)?)?", re.I)
MONTHW = r"(?:январ|феврал|март|апрел|ма[йя]|июн|июл|август|сентябр|октябр|ноябр|декабр)[а-я]*"
TENW = r"(?:двадцать|тридцать|сорок|пятьдесят|шестьдесят|семьдесят|восемьдесят|девяносто)"
DATE_W2 = re.compile(rf"\b(?:(?:{TENW} )?{ORDW} (?:год(?:а|у)?,? )?(?:(?:двадцать|тридцать) )?{ORDW} {MONTHW}|(?:(?:двадцать|тридцать) )?{ORDW} (?:ноль |нуль )?{ORDW} (?:тысяча девятьсот |две тысячи )?(?:{TENW} )?{ORDW})\b", re.I)   # «восемьдесят восьмой седьмое ноября», «четвертое ноль девятое девяносто шестой»
UNITW = r"(?:дом|корпус|квартир[аеу]|кв\.?|офис|под[ъь]езд|строение|этаж|дробь)"
ADDR_W1 = re.compile(rf"\b(?:[а-яё-]+(?:ский|ская|ой) (?:район|область|край),? )?(?:(?:пос[её]лок|село|селе|деревн[яе]|город|станица|хутор) [а-яё-]+(?: [а-яё-]+)?,? )?(?:улиц[аеуы]|ул\.?|проспект[еу]?|переул\w+|бульвар[еу]?|шоссе|площадь) (?:[а-яё-]+,? ){{{{1,3}}}}?(?:дом )?{NW}(?: [а-г](?= (?:корпус|квартир)))?(?:,? {UNITW} (?:{NW}|{ORDW}))*(?:,? {ORDW} этаж)?\b".replace("{{", "{").replace("}}", "}"), re.I)
ADDR_W2 = re.compile(rf"(?<![а-яё])(?:[а-яё-]{{{{4,}}}},? )?(?!(?:{NUMW})\b)[а-яё-]{{{{4,}}}},? {NW}(?:,? {UNITW} (?:{NW}|{ORDW}))+\b".replace("{{", "{").replace("}}", "}"), re.I)
ADDR_W3 = re.compile(rf"\b(?:квартир[аеу]|кв\.?) {NW}\b", re.I)
SAY = r"(?!(?:почт[аеу]|имейл|мейл|e-?mail|это|пишите|адрес|на|диктую|записывайте|запишите|да|так|мой|моя|или|у|меня|ну|электронная|собака)\b)[\wё-]+"
EMAIL_SAID = re.compile(rf"\b{SAY}(?:[ .]{SAY}){{0,7}} соба(?:ка|чка) [\wё-]+(?: (?:тире|дефис) [\wё-]+){{0,3}}(?: точка | ?\. ?| )(?:ру|ком|рф|нет|орг|ам|кз|бай|юа|уз|ru|com|net|org)\b", re.I)
NICK_SAID = re.compile(r"(?i)(?:инстаграм\w*|телеграм\w*|\bинста|\bник)\b[^\n.,;:?!]{0,25}? (?P<a>[\wё]+(?: (?:точка|нижнее подч[её]ркивание|тире|дефис) [\wё]+)+)")
NICK_LABEL = re.compile(r"(?i)\b(?:instagram|инстаграм\w*|инста|insta|telegram|телеграм\w*|тг|skype|скайп|ник|вк|vk)[ \t]?[:=—–-]+[ \t]?(?P<a>(?!https?\b)[A-Za-z][\w.]{2,30}\w)(?![\w@])")
NICK_COL = re.compile(r"(?i)instagram|инстаграм|\bинста|telegram|телеграм|\bтг\b|skype|\bник\b|nick")
PL_W = re.compile(rf"\b[авекмнорстух] {NW} [авекмнорстух] ?[авекмнорстух](?: {NW})?\b", re.I)
LET = r"(?:дабл ?ю|зет|зэт|икс|игрек|эйч|эр|эф|эм|эн|эл|эс|джей|джи|кей|кью|пи|ти|ви|вэ|вай|эй|би|бэ|си|цэ|ди|дэ|гэ|жэ|ка|кэ|пэ|тэ|ха|хэ|ю|у|е|э|а|о|с|в|к|м|н|р|т|х)"
VIN_W = re.compile(rf"\b{LET}(?:[ ,]+(?:{LET}|{NUMW})){{7,}}\b", re.I)
PLATE_W = re.compile(rf"\b{LET} (?:{NUMW})(?: (?:{NUMW})){{0,2}} {LET} {LET}(?:,? (?:регион )?(?:(?:{NUMW}) {ORDW}|{ORDW}|(?:{NUMW})(?: (?:{NUMW})){{0,2}}))?\b", re.I)
PHONE_ONE = re.compile(r"(?<![\d\w])(?:[78][ ,.-]{1,2})?9(?:[ ,.-]{1,2}\d){9}(?!\d)")
PASS_SAID = re.compile(rf"\b(?:{NUMW})(?: (?:{NUMW})){{1,4}},? (?:номер )?(?:{NUMW})(?: (?:{NUMW})){{2,6}}\b", re.I)
OSAGO = re.compile(r"\b([А-ЯA-Z])\1\1 ?(?:№|N)? ?\d{10}\b")
POLICY = re.compile(r"(?<![\w-])[A-ZА-Я]{0,4}-?\d{2,}(?:-\d+)+(?![\w-])")
PASS_FOREIGN = re.compile(r"\b[A-Z]{2} ?\d{7}\b")
PASS_SPLIT = re.compile(rf"(?<!\d)\d{{2}}{SP}?\d{{2}}{SP}\d{{3}}{SP}\d{{3}}(?!\d)")   # 03 14 582 907
PASS_LAT = re.compile(r"(?<![\w-])(?:[A-Z]{2} ?\d{7}|\d[A-ZА-Я]{2} ?\d{6})(?![\w-])")   # MC 1847520, 4АА 182736
ID_BY = re.compile(r"(?<!\w)\d{7}[A-ZА-Я]\d{3}[A-ZА-Я]{2}\d(?!\w)")   # личный номер, Беларусь
ID_AE = re.compile(r"(?<!\d)784-?\d{4}-?\d{7}-?\d(?!\d)")
ID14 = re.compile(r"(?<!\d)[1-6]\d{13}(?!\d)")   # ПИНФЛ, ПИН: Узбекистан, Кыргызстан
IBAN = re.compile(r"(?<!\w)[A-Z]{2}\d{2}(?:[A-Z0-9]{11,30}|(?: [A-Z0-9]{4}){2,7}(?: [A-Z0-9]{1,4})?)(?!\w)")
PLATE_X = re.compile(r"(?<![\w-])(?:\d{4} ?[A-ZА-Я]{2} ?-? ?[0-8]|[A-ZА-Я]{2} ?\d{4} ?- ?[0-8]|[A-ZА-Я] ?\d{4} ?[A-ZА-Я] ?- ?[0-8]"   # Беларусь
                     r"|[A-Z]{2}-\d{3}-[A-Z]{2}|\d{2} [A-Z]{3} (?:0[1-9]|1\d|20)|\d{4} [АВЕКМНОРСТУХABEKMHOPCTYX]{2} \d{2,3}|\d{3} [A-Z]{2,3} (?:0[1-9]|1\d|20)|\d{3}[A-Z]{3}(?:0[1-9]|1\d|20)|\d{2} [A-Z] ?\d{3} ?[A-Z]{2}|\d{2} \d{3} ?[A-Z]{3}|\d{2} [АВЕКМНОРСТУХ]{2} \d{4}|[АВЕКМНОРСТУХABEKMHOPCTYX]{2} ?\d{4} \d{2,3}|\d{2} ?KG ?\d{3} ?[A-Z]{3})(?![\w-])")   # Казахстан, Узбекистан, Кыргызстан
POLICY_X = re.compile(r"(?<![\w-])[A-ZА-Я]{0,4}[ -]?\d{4,}(?:-\d+)*(?: ?№ ?\d{4,})?(?![\w-])")
ID_WORD = re.compile(r"(?i)(?:личн\w+ (?:номер|код)\w*|персональн\w+ (?:номер|код)\w*|\bidnp\b|\bpersonal (?:code|number|no\.?)|\bжсн\b)[ №:.–-]{0,4}(?P<a>\d[\d -]{7,14}\d)(?!\d)")
ID_CITIZEN = re.compile(r"(?i:граждан\w+|гр\.) (?:[А-ЯЁ][А-Яа-яё]+ ?){1,3}[,:]? (?:паспорт )?(?P<a>[A-ZА-Я]{0,2} ?\d{7,9})(?!\d)")
ID_ISSUED = re.compile(r"(?i)(?<![\d\w№-])(?P<a>[A-ZА-Я]{0,2} ?\d{7,10})(?=,? (?:выдан\w*|мвд\b|действует до|действителен))")
ID_KZ = re.compile(r"(?<![\w-])N ?\d{8}(?![\w-])")   # паспорт Казахстана
ID_LIC = re.compile(r"(?i:водительск\w+ (?:удостоверени\w+|прав\w*)|паспорт\w*|\bв/у|\bправа)[ №:сс.ерия]{0,12}(?P<a>[A-ZА-Я]{1,3} ?\d{6,8})(?![\w-])")
ID_BIRTH = re.compile(r"(?<![\w-])[IVXЛХ1]{1,5}-[А-ЯЁ]{2} ?(?:№|N|номер)? ?\d{6}(?!\d)")   # свидетельство о рождении
NICK_BARE = re.compile(r"(?i)(?<![\w@])(?:тг|телега|телеграм\w*|telegram|инста|instagram|вк|ник) (?P<a>(?=[\w.]*[_\d.]\w)[A-Za-z][\w.]{3,30}\w)(?![\w@/])")
PASS_BARE = re.compile(r"(?<![\d\w.,-])\d{2} \d{7}(?!\d)")
BIRTH_EN = re.compile(r"(?i)(?<=birthday )(?:on )?\d{1,2} (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*")


def words_to_digits(s):
    """«девятьсот шестнадцать двести три» -> 916203"""
    out, cur, room = "", None, 0
    for w in re.findall(r"[а-я]+", s.lower()):
        if w in HUND:
            v, size = HUND[w], 100
        elif w in TENS:
            v, size = TENS[w], 10
        elif w in UNITS:
            v, size = UNITS[w], 1
        else:
            continue
        need = 10 if size == 1 and v < 10 else 100
        if cur is not None and v and ((size == 10 and room == 100) or (size == 1 and room >= need)):
            cur += v
        else:
            if cur is not None:
                out += str(cur)
            cur = v
        room = {100: 100, 10: 10, 1: 0}[size]
        if size == 1 and v == 0:
            room = 0
    return out + (str(cur) if cur is not None else "")


# --- адреса -----------------------------------------------------------------
CAPW = r"[А-ЯЁ][а-яё]+(?:-[А-Яа-яЁё]+)*"
ST = (r"(?:ул\.?|улиц[аеуыей]+|пр-?к?т\.?|пр\.|просп\.?|проспект[аеу]?|пер\.?|переул\w+|ш\.|шоссе|наб\.?|набережн\w+|"
      r"б-р|бул\.?|бульвар[аеу]?|пл\.|площад[ьи]|проезд[аеу]?|пр-д|туп\.|тупик[аеу]?|аллея|аллее|мкр\.?|тракт[аеу]?|СНТ|КП|"
      r"\d{1,2}-?[яй] лини[яию]|микрорайон[аеу]?|квартал[аеу]?|снт|кп)")
HNUM = rf"\d{{1,4}}(?:{SP}?[а-яА-Я](?![а-яА-Я]))?(?:[/-]\d{{1,4}}(?:-\d{{1,4}})?[а-яА-Я]?|-[а-гА-Г](?![\w-])|{SP}?к{SP}?\d{{1,2}}(?!\d))?"
G = r"(?:[ \t\u00a0,]*,[ ]*\n[ ]*|[ \t\u00a0,]*)"   # после запятой адрес может продолжиться на новой строке
HOUSE = (rf"(?:{G}(?:дом[ае]?|д\.?|владение|вл\.?|строение|стр\.|участок|уч\.?)?{SP}*{HNUM}(?!\d|[.:]\d|%|{SP}*(?:руб|₽|тыс|час|мин|дн|шт|лет|год|числ|м²|кв\.?{SP}?м|{MONTH})))")
TAIL = (rf"(?:{G}(?:(?:корпус[ае]?|корп\.?|к\.|кабинет[ае]?|каб\.?|секци[яи]|блок|бокс|строени[ея]|стр\.?|литера?|лит\.?|под[ъь]езд|под\.|п\.|этаж|эт\.|квартир[аеыу]|кв\.?|ап\.?|ком\.|"
        rf"офис[ае]?|оф\.?|помещени[ея]|помещ\.?|пом\.?|комната|комн\.?|код домофона|домофон|код|участок|ворота|склад){SP}*№?{SP}*(?:\d{{1,5}}[а-яА-Я]?(?![а-я])|[А-ЯIVX\d-]{{1,6}}(?![а-я]))|\d{{1,2}}(?:-?й)?{SP}(?:этаж|под[ъь]езд|блок|корпус)|\d{{1,4}}{SP}квартира(?![а-я])|цоколь\w*|общежити\w+|(?:дом{SP})?(?:с{SP})?(?:зел[её]н|син|красн|бел|ч[её]рн|сер|ж[её]лт|железн|коричнев)[а-я]+{SP}(?:ворот|забор|калитк|крыш|двер)[а-я]+|(?:БЦ|ТЦ|ТК|ТРЦ|ЖК|литер)?{SP}?[«\"][^»\"\n]{{2,30}}[»\"])(?!{SP}?м[²2]))")
NAME = rf"(?:\d{{1,3}}-?[а-я]{{0,2}}{SP})?(?:{CAPW}|\d+(?:-?[а-я]+)?{SP}{CAPW}|\d+{SP}лет{SP}[А-ЯЁ][А-Яа-яЁё]+|(?:реки|канала|имени|им\.){SP}(?:[А-ЯЁ]\.{SP}?){{0,2}}{CAPW})(?:{SP}(?:чел{SP}|[А-ЯЁ]{SP})?{CAPW}){{0,3}}(?:(?:{SP}[а-яё]{{4,}}){{1,2}}(?={G}(?:д\.?|дом)?{SP}*\d))?"
PRE = (rf"(?:(?<!\d)\d{{6}}{G}|(?<!\w)MD-?\d{{4}}{G})?(?:(?:Россия|РФ){G})?(?:(?:СПб|СПБ|Спб|МСК|Мск|МО|ЛО|СК|КК|РТ|РБ|РО){SP}?,{SP}*)?"
       rf"(?:(?:{CAPW}|г\.{SP}?{CAPW}),{SP}*(?=(?:г\.|[мМ]кр|[мМ]икрорайон|{CAPW}{SP}(?:р-н|район))))?(?:(?:[мМ]кр\.?|[мМ]икрорайон|[рР]айон){SP}{CAPW}(?:-\d{{1,2}})?{G})?(?:{CAPW}{SP}(?:р-н|район),{SP}*)?(?:\d{{1,2}}{SP}(?:квартал|мкр\.?|микрорайон),{SP}*(?=дом|д\.|\d))?"
       rf"(?:(?:СНТ|КП|ЖК|ДНП|СТ){SP}?[«\"][^»\"\n]{{2,30}}[»\"]{G})?(?:(?:{CAPW}{SP}(?:обл\.?|область|области|край|края|крае|респ\.?|р-н|район|района|районе)|(?:Респ\.?|Республика){SP}{CAPW}(?:{SP}\({CAPW}\))?){G}){{0,3}}"
       rf"(?:(?:г\.?|гор\.?|город[ае]?|пос\.?|п\.|пос[её]лок|посёлке|поселке|станица|хутор|аул|кишлак|пгт|с\.|сел[оеу]|дер\.?|деревн[яею]|д\.|х\.|мун\.|ст-ца){SP}*{CAPW}(?:{SP}{CAPW})?{G}|{CAPW}(?:{SP}{CAPW})?{SP}?,{SP}*)?")
ADDR1 = re.compile(rf"{PRE}(?<![\w-]){ST}{SP}*{NAME}(?:{HOUSE}{TAIL}{{0,5}})?")
ADDR2 = re.compile(rf"{PRE}(?<![\w-])(?:\d{{1,2}}-?[а-я]{{1,2}}{SP})?{CAPW}(?:{SP}{CAPW})?{SP}(?:ул\.|улиц\w+|пр-т|пр\.|пр-д|ш\.|пл\.|проспект[аеу]?|переул\w+|пер\.|шоссе|набережн\w+|наб\.|бульвар\w?|б-р|проезд\w?|площад[ьи]|тракт[аеу]?(?![а-яё]))(?:{HOUSE}{TAIL}{{0,5}})?")
ADDR3 = re.compile(rf"(?<![\w-])(?!пл|квартал|проезд|кп|ш\.|аллея){ST}{SP}+[а-яё]{{3,}}(?:{SP}[а-яё]{{3,}})?{G}(?:д\.?|дом)?{SP}*{HNUM}{TAIL}{{0,5}}", re.I)
ADDR4 = re.compile(rf"(?<![\w-])(?!(?:Заказ|Заявк|Договор|Сч[её]т|Акт|Накладн|Артикул|Парти|Приказ|Позици)[а-яё]*\b)(?:{CAPW}(?:{SP}{CAPW})?{SP}?,{SP}*)?{CAPW}(?:{SP}{CAPW})?{G}(?:д\.?|дом)?{SP}*{HNUM}{TAIL}{{1,5}}")
ADDR5 = re.compile(rf"(?<![\w-])(?!(?:Спикер|Оператор|Клиент|Заказ|Участник|Голос)\b)(?:{CAPW}(?:{SP}{CAPW})?{SP}?,{SP}*)?{CAPW}(?:{SP}{CAPW})?{G}(?:д\.?|дом)?{SP}*{HNUM}(?!\d|[.:]\d|%)")
ADDR7 = re.compile(rf"(?i)(?:\bадрес\w*:?|\bжив[уёе]т?{SP}на|\bдоставк\w+{SP}на){SP}+(?P<a>[а-яё]{{4,}}(?:{SP}[а-яё]{{4,}})?{SP}*,?{SP}*\d{{1,3}}{SP}?[а-я]?(?![а-я\d]){TAIL}{{0,4}})")
ADDR6 = re.compile(rf"(?<![\w-])(?:кв\.?|квартир[аеуы]){SP}*№?{SP}*\d{{1,4}}(?![\d]|{SP}?м)", re.I)
# Котельническая 14, Большая Садовая 122
ADDR8 = re.compile(rf"(?<![\w-])(?:{CAPW},{SP})?(?:\d{{1,2}}-?[а-я]{{1,2}}{SP}|{CAPW}{SP})?[А-ЯЁ][а-яё-]*(?:-[А-ЯЁ])?[а-яё]*(?:[сц]к|[ое]в|[нтдрлж])(?:ая|ой|ую){G}(?:дом{SP}|д\.{SP}?)?\d{{1,3}}(?:[/-]\d{{1,4}})?{SP}?[а-яА-Я]?(?![\w%:]|[.,]\d|{SP}*(?:руб|₽|тыс|час|мин|дн|шт|лет|год|числ|м²|раз|чел|{MONTH})){TAIL}{{0,5}}")
# на Ленина 114, Лыткина 14-8, Амирхана 12а-90: улица по фамилии без слова «улица»
GEN = r"[А-ЯЁ][а-яё]{2,}(?:[оеё]ва|[иы]на|[сц]кого|[сц]кой|ого|его|ого|ых|их|ца|ко|а|я|и)"
PLURAL = r"[А-ЯЁ][а-яё]+(?:их|ых) [А-ЯЁ][а-яё]+(?:ов|ев|ей)"   # Советских Пограничников 51
NOTU = rf"(?![\w%:]|[.,]\d|{SP}*(?:руб|₽|р\.|тыс|час|мин|дн|день|шт|лет|год|числ|м²|раз|чел|месяц|недел|кг|млн|процент|{MONTH}))"
ADDR9 = re.compile(rf"(?<![\w-])(?<=[нН]а{SP})(?:{CAPW}{SP})?{GEN},?{SP}(?:д\.?{SP}?|дом{SP})?\d{{1,3}}(?:[/-]\d{{1,4}})?{SP}?(?:[а-г](?![а-я]))?{NOTU}{TAIL}{{0,5}}")
ADDR10 = re.compile(rf"(?<![\w-])(?:{CAPW},{SP})?(?:{CAPW}{SP})?{GEN},?{SP}\d{{1,3}}(?:[а-г](?:[/-]\d{{1,4}})?|[/-]\d{{1,4}}|{SP}?к\d{{1,2}}){NOTU}{TAIL}{{0,5}}")
ADDR14 = re.compile(rf"(?<![\w-]){PLURAL},?{SP}\d{{1,3}}(?:[/-]\d{{1,4}})?[а-г]?{NOTU}{TAIL}{{0,5}}")
ADDR11 = re.compile(rf"(?:СНТ|ДНТ|ДНП|КП){SP}{CAPW}(?:{SP}[А-ЯЁа-яё]{{4,}})?{G}(?:участ\w+|уч\.|дом|д\.){SP}?№?{SP}?\d{{1,4}}")
STREETW = rf"(?!(?:{NUMW}|{ORDW}|обе\w+|все\w*)\b)[а-яё-]{{3,}}(?:ая|ой|ую|[оеё]ва|[иы]на|ого|его|ых|их|ца|са|ии|ни)"
ADDR_W4 = re.compile(rf"(?i:(?<![а-яё])(?:на|с|по|от){SP})(?P<a>(?i:{STREETW}),?{SP}(?i:(?:дом{SP})?{NW}\b(?:,? {UNITW} {NW}\b)*))(?!{SP}?(?i:руб|тыс|час|минут|дн|день|штук|лет|год|числ|раз|человек|месяц|недел|процент|килограмм|{MONTH}|{NUMW}))")
ADDR_W5 = re.compile(rf"(?i)(?<![а-яё])[а-яё-]{{3,}},? (?:дом|корпус) {NW}(?:,? {UNITW} {NW})*\b")
ADDR_W6 = re.compile(rf"(?i)(?:^|\n)[^\n]{{0,40}}\b(?:квартира|дом|корпус|номер дома|номер квартиры)[ ?.:]*\n(?:[^\n:]{{1,25}}:|[-–—])?[ ]*(?P<a>(?:{NW}|\d{{1,4}}))[ .]*(?=\n|$)")
# улицы, которые узнаются без слова «улица»: Космонавтов 46, руставели 112, 4 этаж
KNOWN = (r"(?:Ленина|Кирова|Гагарина|Пушкина|Горького|Чапаева|Калинина|Победы|Фрунзе|Карла Маркса|Маркса|Карла Либкнехта|Либкнехта|Розы Люксембург|Клары Цеткин|Энгельса|Свердлова|Дзержинского|Куйбышева|Орджоникидзе|Чкалова|Жукова|Комарова|Титова|Терешковой|"
         r"Корол[её]ва|Циолковского|Космонавтов|Декабристов|Строителей|Металлургов|Энергетиков|Нефтяников|Газовиков|Ш?ахт[её]ров|Горняков|Химиков|Машиностроителей|Железнодорожников|Авиаторов|Учителей|Партизан|Пионеров|Ветеранов|Добровольцев|Коммунаров|Бакинских комиссаров|Уральских рабочих|Юности|"
         r"Молод[её]жи|Восстания|Революции|Октября|Труда|Свободы|Дружбы|Гоголя|Лермонтова|Толстого|Чехова|Островского|Маяковского|Есенина|Некрасова|Тургенева|Достоевского|Герцена|Белинского|Шевченко|Крупской|Суворова|Кутузова|Ушакова|Нахимова|Матросова|Космодемьянской|Панфилова|Панфиловцев|Гастелло|Руставели|Абая|Навои|"
         r"Тимирязева|Мичурина|Менделеева|Ломоносова|Вавилова|Фучика|Бебеля|Урицкого|Володарского|Щорса|Котовского|Буд[её]нного|Ворошилова|Баумана|Блюхера|Тухачевского|Халтурина|Желябова|Перовской|Плеханова|Луначарского|Репина|Чайковского|Глинки|Мусоргского|Рокоссовского|Конева|Малиновского|Тельмана|Невского|Донского|Тукая|Салавата Юлаева)")
ADDR15 = re.compile(rf"(?<![\w-])(?:{CAPW},{SP})?{KNOWN},?{SP}(?:д\.?{SP}?|дом{SP})?\d{{1,3}}(?:[/-]\d{{1,4}})?{SP}?(?:[а-гА-Г](?![а-яА-Я]))?(?:[/-]\d{{1,4}})?{NOTU}{TAIL}{{0,5}}")
ADDR16 = re.compile(rf"(?i)(?<![\w-])(?:{KNOWN}|[а-яё-]{{4,}}(?:[сц]к|[ое]в|[нт])(?:ая|ой|ую)),?{SP}(?:д\.?{SP}?|дом{SP})?\d{{1,3}}(?:[/-]\d{{1,4}})?(?:{SP}?[а-г](?![а-я]))?{NOTU}{TAIL}{{1,5}}")
ADDR17 = re.compile(rf"(?m)^{CAPW},{SP}(?:{CAPW}{SP}){{0,2}}{CAPW},?{SP}\d{{1,3}}(?:[/-]\d{{1,4}})?{SP}?[а-гА-Г]?{TAIL}{{0,5}}$")   # отдельная ячейка: «Казань, Мусина 61»
ADDR_W7 = re.compile(rf"(?i)(?<![а-яё-])(?:[а-яё-]{{3,}}, )?(?:{KNOWN}|(?-i:[А-ЯЁ])[а-яё-]{{3,}}(?:[сц]к|[ое]в|[нт])(?:ая|ой|ую)) (?:дом )?{NW}\b(?: [а-г]\b)?(?:,? (?:{UNITW} (?:(?:ой|нет|точнее) )?(?:{NW}|{ORDW})\b|{ORDW} (?:под[ъь]езд|этаж)|(?:ой|нет|точнее) {NW}\b))*(?!{SP}?(?:руб|тыс|час|минут|дн|день|штук|лет|год|числ|раз|человек|месяц|недел|процент|килограмм|{MONTH}))")
ADDR_LAT = re.compile(r"(?<!\w)(?:[A-Z][\w'-]+, )?\d{1,3}(?:st|nd|rd|th) (?:microdistrict|mikrorayon|district|street|avenue|quarter|block)(?:, ?(?:building|bldg|bld|house|apt|flat|apartment|entrance|floor)\.? ?\w{1,5})*", re.I)
ADDR_EU = re.compile(r"(?<![\w])(?:[A-Z][\w-]+ )?[A-ZÄÖÜ][\w-]*(?:stra(?:ß|ss)e|str\.|straat|gasse|gracht|weg|platz|allee|laan|plein|gata[n]?|vägen|katu|tie)(?: |, )\d{1,4}(?:[ -]?[a-z0-9]{1,3})?(?:, ?(?:[A-Z]{1,2}-)?\d{4,5}(?: [A-Z]{2})?(?: [A-ZÄÖÜ][\w-]+){1,2})?")
ADDR_INT = re.compile(r"(?<![\w])(?:(?:Flat|Apt|Apartment|Unit|Office)\.? ?\w{1,5}, )?(?:\d{1,4}[A-Za-z]? (?:[A-Z][\w'-]+ ){1,3}(?:Street|St|Avenue|Ave|Road|Rd|Lane|Drive|Boulevard|Blvd|Way|Court|Square|Terrace)\b\.?|(?:[A-Z][\w'-]+ ){1,3}(?:Street|Avenue|Road|Lane|Drive|Boulevard)\.?,? \d{1,4}[A-Za-z]?|(?:[A-Z][\w'-]+ ){1,3}(?:\d{1,3}|Tower \w{1,3}|Residence\w?|Building \w{1,3})(?=, (?:apt|flat|unit|office|villa|[Rr]oom)))"
                      r"(?:, ?(?:[Ff]lat|[Aa]pt|[Aa]partment|[Uu]nit|[Oo]ffice|[Rr]oom|[Ff]loor|[Vv]illa)\.? ?\w{1,5})*(?:, (?:[A-Z][\w-]+ ?){1,3}(?: ?\d{4,5})?)?")
LINE_SPB = rf"(?:\d{{1,2}}-?[яй]{SP}лини[яию](?:{SP}(?:В\.?{SP}?О\.?|П\.?{SP}?С\.?))?|(?:Большо[йм]у?|Средн\w+|Мал\w+){SP}(?:пр\.|пр-т|просп\.|проспект\w?){SP}(?:В\.?{SP}?О\.?|П\.?{SP}?С\.?))"
ADDR12 = re.compile(rf"{PRE}(?<![\w-]){LINE_SPB}{HOUSE}{TAIL}{{0,5}}")
ADDR13 = re.compile(rf"(?:{PRE}|(?:{CAPW},{SP})?(?:{CAPW}{SP}(?:р-н|район),{SP})?)(?:(?:[мМ]кр\.?|[мМ]икрорайон|[мМ]ассив|[кК]вартал){SP}(?:{CAPW}(?:-\d{{1,2}})?|\d{{1,3}}(?:-й)?)|\d{{1,2}}(?:-й)?{SP}(?:квартал|микрорайон|мкр\.?)),?{SP}(?:дом|д\.|корпус|корп\.){SP}?{HNUM}{TAIL}{{0,5}}")
ADDR18 = re.compile(rf"(?<![\w-]){CAPW}(?:{SP}|-)\d{{1,2}},{SP}(?:дом|д\.){SP}?{HNUM}{TAIL}{{0,5}}")   # «Сергели 7, дом 12, квартира 3»
ADDR_EN = re.compile(r"(?:[A-Z][a-z]+, )?(?:[A-Z][\w-]+ ){1,2}(?:street|st|str|avenue|ave|prospekt|pr|lane|road|rd|blvd)\.?,? ?\d+\w?(?:/\d+)?(?:, ?(?:office|apt|flat|bld|building|floor)\.? ?\d+)*")
ADDR_CTX = re.compile(r"адрес|прожива|прописан|зарегистрирован|жив[уёе]т?\b|доставк|приезжай|проживан", re.I)


LOGIN = re.compile(r"(?i)(?<![а-яё])логин\w{0,2}(?: \w{3,6})?[ :–—-]{1,3}(?P<a>(?-i:[a-z])[\w.]{3,30}\w)(?![\w@/])")
ACC = re.compile(r"(?i)(?:лицев\w+ сч[её]т\w*|(?<![\w/])л/с|(?<![\w])лс)[ \u00a0№:]{0,4}(?P<a>\d[\d -]{4,18}\d)(?![\d])")
ACC_COL = re.compile(r"(?i)лицев|(?<!\w)л/с|(?<!\w)лс(?!\w)")
CARD_BAD = re.compile(r"(?i)карт[аеуыо]\w{0,2}[ №:]{0,3}(?P<a>\d{4}[ -]?\d{4}[ -]?\d{4}[ -]?\d{4})(?!\d)")
DOC_COL = re.compile(r"(?i)паспорт|passport|документ|удостоверен|водительск|виза")
DOC_CELL = re.compile(r"[A-ZА-ЯЁ]{1,2} ?\d{6,8}|\d{8,9}")
PASS_ANY = re.compile(r"(?<![\w-])(?:[A-Z]\d{8}|(?=[A-Z0-9]*\d[A-Z0-9]*\d)[A-Z][A-Z0-9]{7,8})(?![\w-])")
PASS_MIL = re.compile(rf"(?i)\b{LET} {LET} (?:{NUMW}|одна|две)(?: (?:{NUMW}|одна|две|миллион\w*|тысяч\w*)){{3,}}")
PLATE_W2 = re.compile(rf"(?i)\b(?:(?:{NUMW}) (?:{NUMW}) {LET}|{LET} {LET}) (?:{NUMW})(?: (?:{NUMW})){{0,2}} {LET} {LET}(?![а-яё])")
POLICY_COL = re.compile(r"(?i)полис|каско|осаго|\bдмс\b|\bомс\b|insurance|policy")
POLICY_CELL = re.compile(r"(?=(?:\D*\d){5})[A-ZА-Я\d][A-ZА-Я\d /-]{5,22}")
POLICY_SER = re.compile(r"(?<![\w-])[A-ZА-Я]{2,4}-\d{4}-\d{6,}(?![\w-])")
PHONE_SEV = re.compile(r"(?<![\d\w+.,-])(?:\d-\d{2}-\d{2}-\d{2}|[2-7] \d{3} \d{2} \d{2}|9 \d{3} \d{3} \d{3})(?![\d\w-])")
YEAR2K = re.compile(rf"(?i)\b(?:(?:двадцать|тридцать) )?{ORDW} {MONTHW} двухтысячн\w+")
YEAR_FIRST = re.compile(rf"(?i)\b(?:сорок|пятьдесят|шестьдесят|семьдесят|восемьдесят|девяносто) {ORDW} (?:год(?:а|у)?,? )?(?:(?:двадцать|тридцать) )?{ORDW} {MONTHW}")


def rest(text, hint_at, seg_start, lim):
    """Номера, которые узнаются по подписи рядом или по шапке колонки."""
    out = []
    add = lambda a, b, t, p: out.append(Span(a, b, t, p, False))
    for rx, t in ((ACC, "СЧЕТ"), (CARD_BAD, "КАРТА")):
        for m in rx.finditer(text):
            add(m.start("a"), m.end("a"), t, 91)
    for m in re.finditer(r"(?m)^[^\n]{5,24}$", text):   # ячейка целиком
        h = hint_at(m.start())
        if not h or seg_start(m.start()) != m.start():
            continue
        s = m[0].strip()
        a = m.start() + m[0].index(s)
        if DOC_COL.search(h) and DOC_CELL.fullmatch(s):
            add(a, a + len(s), "ПАСПОРТ", 90)
        elif POLICY_COL.search(h) and POLICY_CELL.fullmatch(s):
            add(a, a + len(s), "ПОЛИС", 90)
        elif ACC_COL.search(h) and re.fullmatch(r"\d[\d -]{4,18}\d", s):
            add(a, a + len(s), "СЧЕТ", 91)
    for m in PASS_ANY.finditer(text):
        if re.search(r"(?i)паспорт|passport", text[max(0, m.start() - 60):m.start()]):
            add(m.start(), m.end(), "ПАСПОРТ", 72)
    for m in PASS_MIL.finditer(text):
        add(m.start(), m.end(), "ПАСПОРТ", 83)
    for m in PLATE_W2.finditer(text):
        add(m.start(), m.end(), "ГОСНОМЕР", 82)
    for m in POLICY_SER.finditer(text):
        if re.search(r"(?i)полис|страхов", text[max(0, m.start() - 250):m.start()]):
            add(m.start(), m.end(), "ПОЛИС", 88)
    for m in PHONE_SEV.finditer(text):
        if not m[0].startswith("9 ") or ctx(text, m.start(), "ТЕЛЕФОН", lim(m.start(), 30), hint_at(m.start())) or re.search(r"(?i)(?:личн\w+|номер\w*)[ :]*$", text[max(0, m.start() - 14):m.start()]):
            add(m.start(), m.end(), "ТЕЛЕФОН", 78)
    for rx in (YEAR2K, YEAR_FIRST):
        for m in rx.finditer(text):
            add(m.start(), m.end(), "ДАТА_РОЖД", 78)
    return out


def find(text, hint_at, seg_start=lambda i: 0):
    """Все совпадения слоя 1. hint_at(i) -> заголовок колонки/ячейки для позиции i."""
    out = []
    # у ячейки со своей подписью соседние ячейки подсказкой не считаются
    lim = lambda i, back: min(back, i - seg_start(i)) if hint_at(i) else back
    add = lambda m, t, p, sure=True: out.append(Span(m.start(), m.end(), t, p, sure))

    for m in EMAIL.finditer(text):
        add(m, "EMAIL", 100)
    for m in EMAIL_WORDS.finditer(text):
        add(m, "EMAIL", 99)
    for m in EMAIL_GAP.finditer(text):
        add(m, "EMAIL", 100, False)
    for m in EMAIL_SAID.finditer(text):
        add(m, "EMAIL", 98, False)
    for m in LINK.finditer(text):
        add(m, "АККАУНТ", 99)
    for m in HANDLE.finditer(text):
        add(m, "АККАУНТ", 95)
    for rx, p in ((NICK_SAID, 84), (NICK_LABEL, 95), (NICK_BARE, 84), (LOGIN, 84)):
        for m in rx.finditer(text):
            out.append(Span(m.start("a"), m.end("a"), "АККАУНТ", p, rx is NICK_LABEL))
    for m in re.finditer(r"(?m)^[A-Za-z][\w.-]{2,30}$", text):
        if NICK_COL.search(hint_at(m.start())) and seg_start(m.start()) == m.start():
            add(m, "АККАУНТ", 95)
    for m in VIN.finditer(text):
        add(m, "VIN", 94)

    for m in SNILS_F.finditer(text):
        add(m, "СНИЛС", 93)
    for m in CARD_F.finditer(text):
        add(m, "КАРТА", 92, luhn_ok(digits(m[0])))
    for m in NUM.finditer(text):
        d, h = digits(m[0]), hint_at(m.start())
        near = last_ctx(text, m.start(), ("ИНН", "ОГРН", "СНИЛС", "ТЕЛЕФОН", "ПАСПОРТ", "ПОЛИС"), lim(m.start(), 45), h)
        n, solid = len(d), m[0].isdigit()
        if near == "ПОЛИС" and n == 16:
            add(m, "ПОЛИС", 96)
        elif near == "ИНН" and n in (9, 10, 11, 12):
            add(m, "ИНН", 96, inn_ok(d))
        elif near == "ОГРН" and n in (13, 15):
            add(m, "ОГРН", 96, ogrn_ok(d))
        elif near == "СНИЛС" and n in (10, 11):
            add(m, "СНИЛС", 96, snils_ok(d))
        elif n == 20 and d[0] in "34":
            add(m, "СЧЕТ", 90)
        elif solid and n in (13, 15) and ogrn_ok(d):
            add(m, "ОГРН", 90)
        elif 15 <= n <= 19 and solid and luhn_ok(d):
            add(m, "КАРТА", 89)
        elif solid and n == 12 and inn_ok(d):
            add(m, "ИНН", 88)
        elif solid and n == 10 and inn_ok(d) and near not in ("ТЕЛЕФОН", "ПАСПОРТ") and not re.search(r"заказ|№|номер|артикул|order|\bid\b|код|накладн", h, re.I):
            add(m, "ИНН", 88, d[0] != "9")
        elif solid and n == 16 and re.match(r"220[0-4]|4|5[1-5]", d) and not re.search(r"заказ|№|номер|артикул|order|\bid\b|код|накладн|трек|полис|омс", h or text[max(0, m.start() - 30):m.start()], re.I):
            add(m, "КАРТА", 74, False)   # номер с опечаткой: контрольная сумма не сошлась, но это карта
        elif solid and n == 12 and near is None and CTX["ИНН"].search(text[max(0, m.start() - 220):m.start()]):
            add(m, "ИНН", 75, False)   # «счет на ИНН прежний?» и номер через сообщение
        elif near == "ТЕЛЕФОН" and h and n in (10, 11):   # городской номер в колонке «Телефон»
            add(m, "ТЕЛЕФОН", 87)
        elif solid and n == 11 and snils_ok(d) and d[0] not in "78":
            add(m, "СНИЛС", 86, False)

    for rx, p in ((PHONE, 85), (PHONE_WRAP, 85), (PHONE_INT, 85), (PHONE_KZ, 85), (PHONE_CIS, 82), (PHONE_BY, 85), (PHONE_KG, 82), (PHONE_ODD, 82), (PHONE_CITY, 84), (PHONE10, 84), (PHONE_BARE, 83)):
        for m in rx.finditer(text):
            s = m.start()
            lead = len(m[0]) - len(m[0].lstrip(" ("))
            if m[0].lstrip().startswith("(") and ")" in m[0]:
                lead = 0
            out.append(Span(s + lead, m.end(), "ТЕЛЕФОН", p))
    for m in PHONE_0.finditer(text):
        add(m, "ТЕЛЕФОН", 76, ctx(text, m.start(), "ТЕЛЕФОН", lim(m.start(), 30), hint_at(m.start())))
    for m in PHONE_9.finditer(text):
        if len(digits(m[0])) == 9:
            add(m, "ТЕЛЕФОН", 62, False)
    for m in PHONE_LOCAL.finditer(text):
        if ctx(text, m.start(), "ТЕЛЕФОН", lim(m.start(), 30), hint_at(m.start())) or re.search(r"\d\d[- ]?\d\d(?: или| и|,) $", text[max(0, m.start() - 12):m.start()]):   # «… 67 89 или 345-67-89»
            add(m, "ТЕЛЕФОН", 80)
    for m in NUMRUN.finditer(text):
        n = len(words_to_digits(m[0]))
        near = last_ctx(text, m.start(), ("ИНН", "СНИЛС", "ТЕЛЕФОН", "ПАСПОРТ", "ПОЛИС"), lim(m.start(), 60), hint_at(m.start()))
        if near in ("ИНН", "СНИЛС", "ПОЛИС", "ПАСПОРТ") and n > 8:
            add(m, near, 81, False)
        elif n in (10, 11):
            add(m, "ТЕЛЕФОН", 80)
        elif n in (7, 9) and near == "ТЕЛЕФОН" or n == 9:
            add(m, "ТЕЛЕФОН", 62, False)
        elif n > 11:
            add(m, "СЛОВАРЬ", 79, False)
    # номер словами, разорванный репликой собеседника
    runs = [(m, words_to_digits(m[0])) for m in NUMRUN.finditer(text)]
    for (a, x), (b, y) in zip(runs, runs[1:]):
        gap = text[a.end():b.start()]
        if gap.count("\n") in (1, 2) and len(gap) < 60 and 3 < len(x) < 10 and len(x + y) in (10, 11) and re.match(r"[78]?9", x):
            add(a, "ТЕЛЕФОН", 80)
            add(b, "ТЕЛЕФОН", 80)
    for m in PASS_SAID.finditer(text):
        if last_ctx(text, m.start(), ("ПАСПОРТ", "ТЕЛЕФОН"), 60) == "ПАСПОРТ":
            add(m, "ПАСПОРТ", 82, False)
    for m in PHONE_ONE.finditer(text):
        add(m, "ТЕЛЕФОН", 80)
    for m in VIN_W.finditer(text):
        ws = re.findall(r"[а-яё]+", m[0].lower())
        if sum(w not in UNITS and w not in TENS and w not in HUND for w in ws) > 2 and sum(w in UNITS or w in TENS or w in HUND for w in ws) > 3:
            add(m, "VIN", 83, False)
    for m in PLATE_W.finditer(text):
        add(m, "ГОСНОМЕР", 79, False)
    for m in PL_W.finditer(text):
        add(m, "ГОСНОМЕР", 79, False)
    for m in OSAGO.finditer(text):
        add(m, "ПОЛИС", 88)
    for m in re.finditer(r"\b[А-ЯA-Z]{2,3} ?№? ?\d{10}\b", text):
        if ctx(text, m.start(), "ПОЛИС", lim(m.start(), 30), hint_at(m.start())):
            add(m, "ПОЛИС", 97)
    for m in POLICY.finditer(text):
        if len(digits(m[0])) > 6 and ctx(text, m.start(), "ПОЛИС", lim(m.start(), 30), hint_at(m.start())):
            add(m, "ПОЛИС", 88)
    for m in PASS_FOREIGN.finditer(text):
        if ctx(text, m.start(), "ПАСПОРТ", lim(m.start(), 40), hint_at(m.start())) or re.search(r"патент|виз[аы]", text[max(0, m.start() - 40):m.start()], re.I):
            add(m, "ПАСПОРТ", 88)
    for m in PASS_LAT.finditer(text):
        if not re.search(r"(?:заказ|накладн|артикул|\bарт|серийн|счёт|счет|договор|партии|заявк)\w*\.?[ №:]*$", text[max(0, m.start() - 22):m.start()], re.I):
            add(m, "ПАСПОРТ", 71, False)
    for m in PASS_SPLIT.finditer(text):
        if last_ctx(text, m.start(), ("ПАСПОРТ", "ИНН", "СНИЛС", "ТЕЛЕФОН"), lim(m.start(), 40), hint_at(m.start())) == "ПАСПОРТ":
            add(m, "ПАСПОРТ", 97)
    for m in ID_BY.finditer(text):
        add(m, "ПАСПОРТ", 90)
    for m in ID_AE.finditer(text):
        add(m, "ПАСПОРТ", 91)
    for m in ID14.finditer(text):
        if re.search(r"пинфл|\bпин\b|\bинн\b|pinfl", text[max(0, m.start() - 30):m.start()] + " " + hint_at(m.start()), re.I):
            add(m, "ИНН", 96)
    for m in IBAN.finditer(text):
        s = re.sub(r"\s", "", m[0])
        good = int("".join(str(int(c, 36)) for c in s[4:] + s[:4])) % 97 == 1
        if 15 <= len(s) <= 34 and (good or re.search(r"iban|сч[её]т|р/с|\bacc", text[max(0, m.start() - 40):m.start()] + " " + hint_at(m.start()), re.I)):
            add(m, "СЧЕТ", 95, good)
    for m in PLATE_X.finditer(text):
        add(m, "ГОСНОМЕР", 63, False)
    for m in POLICY_X.finditer(text):
        if len(digits(m[0])) > 5 and re.search(r"полис\w*(?: (?:номер|осаго|каско|омс|дмс))?[ №:]*$", text[max(0, m.start() - 25):m.start()], re.I):
            add(m, "ПОЛИС", 97)
    for rx, p in ((ID_WORD, 97), (ID_CITIZEN, 90), (ID_ISSUED, 87), (ID_LIC, 90)):
        for m in rx.finditer(text):
            out.append(Span(m.start("a"), m.end("a"), "ПАСПОРТ", p, rx is ID_WORD))
    for m in ID_BIRTH.finditer(text):
        add(m, "ПАСПОРТ", 91)
    for m in re.finditer(rf"(?i)рожден\w* (?P<a>(?:{TENW} )?{ORDW})\b(?! {MONTHW})", text):   # «год рождения восемьдесят седьмой»
        out.append(Span(m.start("a"), m.end("a"), "ДАТА_РОЖД", 77, False))
    for m in ID_KZ.finditer(text):
        add(m, "ПАСПОРТ", 72, False)
    for m in PASS_BARE.finditer(text):
        add(m, "ПАСПОРТ", 70, False)

    for rx, back in ((PASS_CTX, 60), (PASS_INT, 40)):
        for m in rx.finditer(text):
            if last_ctx(text, m.start(), ("ПАСПОРТ", "ИНН", "СНИЛС", "ТЕЛЕФОН"), lim(m.start(), back), hint_at(m.start())) == "ПАСПОРТ":
                add(m, "ПАСПОРТ", 97)
    for m in PASS_F.finditer(text):
        add(m, "ПАСПОРТ", 82, False)
    for m in DEPT.finditer(text):
        left = text[max(0, m.start() - 30):m.start()] + hint_at(m.start())
        if re.search(r"подразд|к/п", left, re.I) or (re.search(r"\bкод\b", left, re.I) and re.search("паспорт|выдан", text[max(0, m.start() - 160):m.start()], re.I)):
            add(m, "ПАСПОРТ", 82)

    for m in PLATE.finditer(text):
        add(m, "ГОСНОМЕР", 81)
    for m in PLATE_S.finditer(text):
        if ctx(text, m.start(), "АВТО", lim(m.start(), 40), hint_at(m.start())):
            add(m, "ГОСНОМЕР", 80)

    for m in DATE.finditer(text):
        after = text[m.end():m.end() + 14]
        if re.match(r"\]?,? ?\d{1,2}:\d\d", after):   # отметка времени в переписке
            continue
        if ctx(text, m.start(), "ДР", lim(m.start(), 28), hint_at(m.start())) or re.match(r"\s?(?:г\.?\s?)?(?:р\.|рожд|года рожд)", after, re.I):
            add(m, "ДАТА_РОЖД", 79)
        elif hint_at(m.start()) and re.fullmatch(r".*(?:19[2-9]\d|200\d)|(?:19[2-9]\d|200\d)-.*", m[0]) and seg_start(m.start()) == m.start():
            add(m, "ДАТА_РОЖД", 60, False)
        elif re.fullmatch(r"\d{1,2}(?:[./]\d{1,2}[./]| [а-яё]+ )(?:19[3-9]\d|200\d)(?: года)?", m[0], re.I) and not re.search(r"(?:\bот|закон\w*|приказ\w*|договор\w*|выдан\w*|№ ?\S+|\bс|\bпо|\bдо)[ \u00a0:]*$", text[max(0, m.start() - 25):m.start()], re.I):
            add(m, "ДАТА_РОЖД", 58, False)   # старая дата отдельной ячейкой: скорее всего, день рождения
    for m in re.finditer(r"(?<![\d.,])\d{1,2}[./]\d{1,2}(?![\d.,/])", text):   # «07.09» в колонке «ДР»
        if hint_at(m.start()) and CTX["ДР"].search(hint_at(m.start())) and seg_start(m.start()) == m.start():
            add(m, "ДАТА_РОЖД", 78)
    for m in re.finditer(rf"(?<!\d)(?:19|20)\d{{2}}(?: года| г\.)?,? \d{{1,2}} {MONTH}(?= (?:г\. ?)?рожд)", text, re.I):   # «1940 года, 8 мая рождения»
        add(m, "ДАТА_РОЖД", 80)
    for m in DATE_W2.finditer(text):
        if re.search(r"рожд|родил|именин|год ваш", text[max(0, m.start() - 90):m.start()], re.I):
            add(m, "ДАТА_РОЖД", 82, False)
    for m in YEAR_GR.finditer(text):
        add(m, "ДАТА_РОЖД", 78)
        tail = re.match(rf"\s?(?:г\.?\s?р\.?|года рождения|г\. рождения),? \d{{1,2}} {MONTH}", text[m.end():m.end() + 45], re.I)
        if tail:
            out[-1].stop += tail.end()
    for m in re.finditer(r"(?<![\d.])\d{1,2}\.\d{2}(?=\.? (?:др\b|д\.\s?р|день рожд|рожд))", text):
        add(m, "ДАТА_РОЖД", 78)
    for m in DATE_W.finditer(text):
        if re.search(r"рожд|родил|именин", text[max(0, m.start() - 90):m.start()], re.I) or re.search(r"(?:десят|сороков|девяност)\w*(?: \w+)?$", re.sub(" года$", "", m[0])) and len(m[0].split()) > 2:
            add(m, "ДАТА_РОЖД", 78, False)
    for m in BIRTH_EN.finditer(text):
        add(m, "ДАТА_РОЖД", 78)

    for rx, p in ((ADDR1, 70), (ADDR2, 70), (ADDR4, 68), (ADDR3, 66), (ADDR8, 59), (ADDR_EN, 71), (ADDR_W1, 67), (ADDR_W2, 65), (ADDR_W3, 60), (ADDR12, 70), (ADDR13, 70), (ADDR9, 58), (ADDR10, 58), (ADDR14, 58), (ADDR11, 69), (ADDR_W5, 61), (ADDR_EU, 71), (ADDR_INT, 71), (ADDR_LAT, 71), (ADDR15, 64), (ADDR16, 63), (ADDR17, 62), (ADDR18, 70), (ADDR_W7, 59)):
        for m in rx.finditer(text):
            s = m.start() + len(m[0]) - len(m[0].lstrip(" ,\t\u00a0"))
            out.append(Span(s, m.end(), "АДРЕС", p, p not in (58, 59, 61) and any(c.isdigit() for c in m[0])))
    for m in ADDR5.finditer(text):
        if ADDR_CTX.search(text[max(0, m.start() - 35):m.start()] + " " + hint_at(m.start())):
            add(m, "АДРЕС", 65)
    for m in ADDR7.finditer(text):
        out.append(Span(m.start("a"), m.end("a"), "АДРЕС", 64, False))
    for rx, p in ((ADDR_W4, 58), (ADDR_W6, 58)):
        for m in rx.finditer(text):
            out.append(Span(m.start("a"), m.end("a"), "АДРЕС", p, False))
    for m in ADDR6.finditer(text):
        add(m, "АДРЕС", 60)
    out += rest(text, hint_at, seg_start, lim)
    for s in out:   # плюс перед номером относится к номеру
        if s.type == "ТЕЛЕФОН" and s.start and text[s.start - 1] == "+":
            s.start -= 1
    return _joined(out)


def _joined(spans):
    """Пересекающиеся находки одного адреса, даты рождения или телефона берём целиком, а не лучшую половину."""
    rest, last = [s for s in spans if s.type not in ("АДРЕС", "ДАТА_РОЖД", "ТЕЛЕФОН")], {}
    for s in sorted((s for s in spans if s.type in ("АДРЕС", "ДАТА_РОЖД", "ТЕЛЕФОН")), key=lambda s: (s.start, -s.stop)):
        p = last.get(s.type)
        if p and s.start < p.stop:
            p.stop, p.prio, p.sure = max(p.stop, s.stop), max(p.prio, s.prio), p.sure or s.sure
        else:
            last[s.type] = s
            rest.append(s)
    return rest


def resolve(spans):
    """Пересечения: побеждает приоритет, потом длина. Хвосты проигравшего не теряем (см. detect)."""
    taken, starts = [], []   # уже выбранные не пересекаются, поэтому достаточно сравнить с двумя соседями
    for s in sorted(spans, key=lambda s: (-s.prio, -(s.stop - s.start), s.start)):
        i = bisect_right(starts, s.start)
        if s.stop > s.start and (i == 0 or taken[i - 1].stop <= s.start) and (i == len(taken) or s.stop <= taken[i].start):
            taken.insert(i, s)
            starts.insert(i, s.start)
        elif s.type == "АДРЕС" and s.stop > s.start:   # индекс оказался концом паспорта: остальной адрес не теряем
            a, b = s.start, s.stop
            for t in taken:
                if t.start < b and a < t.stop:
                    a, b = (t.stop, b) if b - t.stop > t.start - a else (a, t.start)
            if b - a > 5 and (a, b) != (s.start, s.stop):
                j = bisect_right(starts, a)
                if (j == 0 or taken[j - 1].stop <= a) and (j == len(taken) or b <= taken[j].start):
                    taken.insert(j, Span(a, b, s.type, s.prio, s.sure))
                    starts.insert(j, a)
    return taken
