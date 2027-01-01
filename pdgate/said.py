"""Расшифровки звонков: номера, адреса и почта, которые диктуют словами («пи ноль один два шесть», «билдинг пэ ноль семь»)."""
import re

from .rules import LET, MONTHW, NUMW, ORDW, TENW, Span, words_to_digits

LT = rf"(?:{LET}|эль|ас|зэд|дабл ю|джи|йу)"
NM = rf"(?:{NUMW}|тысяч[аиу]?|две|одна|нуля|ноля)"
SIGN = r"(?:дефис|тире|дробь|слэш|слеш)"
NOT_MONEY = rf"(?![ ,]{{1,2}}(?:руб|тыс|час|минут|дн|день|штук|лет|год|числ|раз|человек|месяц|недел|процент|килограмм|дирхам|долл|евро|тенге|сом|сум|лари|драм|лир|манат|{MONTHW}))"
SERIES = re.compile(rf"(?i)(?<![\w-])(?:плюс[ ,]+)?(?:(?:{NM}|{LT}|{SIGN}|{ORDW})[ ,]{{1,2}}){{4,}}(?:{NM}|{LT})(?![\w-]){NOT_MONEY}")
CUES = [(re.compile(rf"(?i)(?<![а-яё])(?:{w})"), t) for w, t in (
    (r"полис|страхов|мембер|карточк", "ПОЛИС"), (r"паспорт|ай ?ди|эмирейтс|водит|права|лайсенс|удостоверен", "ПАСПОРТ"), (r"инн|иин|пин(?:фл)?(?![а-яё])|личн\w+ номер", "ИНН"),
    (r"телефон|звон|набер|ватсап|вотсап|перезвон", "ТЕЛЕФОН"), (r"номер", "СЛОВАРЬ"))]
CAR = re.compile(r"(?i)номер|машин|авто|прицеп|тягач|плейт|парков|такси|кобальт|приус|камри|водител")
NRUN = rf"{NM}(?: {NM}){{0,5}}"
PLATES = [re.compile(rf"(?i)(?<![\w-]){x}(?![\w-])") for x in (
    rf"{NRUN} {LT}(?: {LT}){{0,2}} (?:{NUMW})(?: (?:{NUMW}))?", rf"{LT}(?: {LT})? {NRUN} {LT} {LT}(?: (?:{NUMW})(?: (?:{NUMW}))?)?", rf"{LT} (?:{NUMW})(?: (?:{NUMW})){{2,4}} {LT} (?:{NUMW})", rf"{LT}{{1,2}} (?:{TENW} (?:{NUMW}) ?){{2,3}}")]
GULF = re.compile(rf"(?i)(?<![\w-])(?:дубай|шардж[аи]|абу[- ]даби|аджман),? (?:{LT}|{NUMW}),? (?P<a>(?:{NUMW})(?: (?:{NUMW})){{1,5}})(?![\w-]){NOT_MONEY}")

# --- адреса словами ---------------------------------------------------------------
KEY = r"(?:сити|кластер\w*|билдинг|дистрикт|резиденс\w*|тауэр\w*|стрит|сокак|сокагы|квартал|микрорайон|улиц[аеуы]|бульвар\w*|махалл\w+|серкл|вилладж|марин[аеу]|джумейр[аеу]|барш[аеу]|даунтаун\w?|бэй|хиллс|хайтс|гейт|проспект\w*|массив|парк|пойнт|поинт|вью|плаза|аль [а-яё]+|эль [а-яё]+)"
VAL = rf"(?:{LT} )?{NM}(?: {NM}){{0,4}}"
LAST = re.compile(rf"(?i)(?<![а-яё-])(?:дом|квартира|кв|вилла|офис|билдинг|дверь|апартаменты|корпус),? {VAL}(?![а-яё-]){NOT_MONEY}")
FILL = set("да нет так ну вот это адрес записывайте запишите пишите значит угу ага смотрите мой моя наш наша живу живем дом там тут потом только хорошо ладно пожалуйста спасибо алло здравствуйте".split())
STREETS = r"(?:достык|аба[йя]|женис|чуй|манас\w?|навои|рудаки|руставели|рустави|комитас\w?|баграмян\w?|туманян\w?|лусаворича|чавчавадзе|агмашенебели|ататюрка?|низами|бун[её]дкор|мустакиллик|сейфуллин\w?)"
DIRECT = [re.compile(rf"(?i)(?<![а-яё-]){x}(?![а-яё-]){NOT_MONEY}") for x in (
    rf"(?:[а-яё-]+ )?{STREETS},? (?:дом )?{NM}(?: {NM}){{0,2}}(?:-[а-г])?(?:,? (?:{ORDW} (?:под[ъь]езд|этаж)|квартира {VAL})){{0,3}}",
    rf"(?:[а-яё-]+ ){{1,2}}(?:бульвары|проспекти|сокак|махаллеси|стрит|кучаси|к[оу]шеси),? (?:дом )?{NM}(?: {NM}){{0,2}}(?: [а-г])?(?:,? (?:квартира|вилла|дверь|дом) {VAL}){{0,3}}",
    rf"(?:[а-яё-]{{4,}} )?{ORDW} (?:микрорайон|квартал|мкр),? (?:дом )?{NM}(?: {NM}){{0,2}}(?:,? (?:квартира|под[ъь]езд|корпус) (?:{VAL}|{ORDW})){{0,3}}",
    rf"[а-яё-]+ (?:{NM} )?(?:стрит|билдинг|тауэр) (?:{NM} |ту )?(?:{NM} )?(?:[а-г] )?(?:вилла|квартира|офис) {VAL}")]

# --- почта и английский ------------------------------------------------------------
DOT, AT = r"(?:точка|тчк|дот)", r"(?:соба(?:ка|чка)|эт)"
MAIL = re.compile(rf"(?i)(?<![\w-])(?P<a>[\wё-]+(?: (?:{DOT}|тире|дефис|(?:нижнее )?подч[её]ркивание) [\wё-]+){{0,4}} соба(?:ка|чка) [\wё-]+(?: (?:тире|дефис) [\wё-]+){{0,2}}(?: {DOT} [а-яёa-z]{{2,6}}){{1,2}})(?![\wё-])")
MAIL_EN = re.compile(r"(?i)(?<![\w-])[\w-]+(?: (?:dot|dash|underscore|hyphen) [\w-]+){0,4} at [\w-]+(?: (?:dash|hyphen) [\w-]+)?(?: dot [a-z]{2,6}){1,2}(?![\w-])")
ONE = "zero|oh|one|two|three|four|five|six|seven|eight|nine"
EN = rf"(?:{ONE}|ten|eleven|twelve|(?:thir|four|fif|six|seven|eigh|nine)teen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|double|triple|hundred)"
PHONE_EN = re.compile(rf"(?i)(?<![\w-])(?:plus )?{EN}(?:[ ,-]{{1,2}}{EN}){{5,}}(?![\w-])")
MON = "january|february|march|april|may|june|july|august|september|october|november|december"
ORD = r"(?:(?:twenty|thirty)[ -])?(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|\w+teenth|twentieth|thirtieth)"
BIRTH_EN = re.compile(rf"(?i)(?<![\w-])(?:(?:the )?{ORD} (?:of )?(?:{MON})|(?:{MON}) (?:the )?{ORD}),? (?:nineteen|two thousand(?: and)?|twenty)(?:[ -]{EN}){{0,2}}(?![\w-])")


def find(text):
    out = []
    add = lambda a, b, t, p: out.append(Span(a, b, t, p, False))
    for m in MAIL.finditer(text):
        add(m.start("a"), m.end("a"), "EMAIL", 97)
    for m in MAIL_EN.finditer(text):
        add(m.start(), m.end(), "EMAIL", 97)
    for m in PHONE_EN.finditer(text):
        add(m.start(), m.end(), "ТЕЛЕФОН", 80)
    for m in BIRTH_EN.finditer(text):
        add(m.start(), m.end(), "ДАТА_РОЖД", 78)
    if not re.search(rf"(?i)\b(?:{NUMW})\b", text):
        return out
    for m in SERIES.finditer(text):
        n, letters = len(words_to_digits(m[0])), len(re.findall(rf"(?i)(?<![а-яё]){LT}(?![а-яё])", m[0]))
        back = text[max(0, m.start() - 110):m.start()]
        near = max(((x.start(), t) for rx, t in CUES for x in rx.finditer(back)), default=None)
        if re.search(r"(?i)заказ|накладн|трек|артикул|сч[её]т-?фактур|договор", back[-70:]):
            continue
        if near and (n > 6 or n > 4 and letters > 1):
            add(m.start(), m.end(), near[1], 83 if n > 11 or letters else 79)
    for rx in PLATES:
        for m in rx.finditer(text):
            if CAR.search(text[max(0, m.start() - 70):m.start()]) and 2 < len(words_to_digits(m[0])) < 8:
                add(m.start(), m.end(), "ГОСНОМЕР", 78)
    for m in GULF.finditer(text):
        if len(words_to_digits(m["a"])) > 2:
            add(m.start("a"), m.end("a"), "ГОСНОМЕР", 78)
    for rx in DIRECT:
        for m in rx.finditer(text):
            a = m.start()
            w = re.match(r"(?i)(?:(?:на|в|по|у|с|из|от|это|адрес|я|мы|дом|а|и|да|до) )+", m[0])
            add(a + (w.end() if w else 0), m.end(), "АДРЕС", 64)
    for m in LAST.finditer(text):   # «интернэшнл сити, персия кластер, билдинг пэ ноль семь, квартира …»: идём влево по кусочкам
        line = text.rfind("\n", 0, m.start()) + 1
        start, left = m.start(), text[line:m.start()]
        seen = False
        while (x := re.search(r"(?:^|(?<=[,:?] )|(?<=[,:?]))(?P<p>[^,:?\n.]+), ?$", left)):
            p = x["p"].strip()
            ws = p.lower().split()
            key = re.search(rf"(?i)(?<![а-яё]){KEY}(?![а-яё])", p)
            if not (key or re.search(rf"(?i)(?<![а-яё]){NM}(?![а-яё])", p) and len(ws) < 5 or seen and len(ws) < 3) or len(ws) < 3 and set(ws) & FILL:
                break
            a = x.start("p") + x["p"].index(p)
            if len(ws) > 4 and key:   # «адрес чтобы в письме был точный интернэшнл сити»
                a += len(" ".join(p[:key.start()].split(" ")[:-2])) + 1 if p[:key.start()].count(" ") > 1 else 0
                start = line + a
                seen = True
                break
            start, left, seen = line + a, left[:a], seen or bool(key)
        if seen:
            add(start, m.end(), "АДРЕС", 66)
    return out
