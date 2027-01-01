"""Имена иностранцев латиницей: Hannes Weber, Ravi Menon, «ключи у Jose».

Список: частые имена по странам (sigpwned/popular-names-by-country-dataset) и личные имена из Wikidata, оба CC0.
Собирает tools/build_latin_names.py.
"""
import gzip
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from .context import EN
from .rules import Span

# частые имена, которые чаще встречаются как обычные слова, месяцы, города и марки: в одиночку человеком не считаем
WORDS = set("""an ana ah ao do ha ho so than won ya ye yu ju ji si se lan lin min ming mina mira vita vera nova nil pol prem ren san seo saga said sultan princess lovely mate monte august june april may junior angel
atlas aria alma aurora chin chun christian christina daisy dion finn fran georgia grace harper hudson hung igor ion iris ivy jade joy jules lily luna mark max maxim maya milan noah ora paris regina robin roman rose rowan rory stella summer
tara theo tim tom trinidad victor victoria viola violet virginia willow wilson woo zion zoe lara leon leo logan marina maria linda sofia sophia liberty carolina dan dora ella faith hope bill will art drew sky ray rich
""".split())
# марки, программы и слова, которые встречаются в списке имён или рядом с ними
BRAND = set("""java javascript python kotlin swift ruby django laravel docker jenkins figma jira slack skype zoom telegram whatsapp teams canva notion tilda google apple amazon microsoft adobe oracle samsung xiaomi huawei sony philips bosch makita siemens
toyota honda hyundai nissan mazda ford audi skoda renault geely haval chery exeed omoda mercedes tesla lexus kia lada volvo porsche ferrari opel bmw suzuki subaru mitsubishi volkswagen fiat peugeot citroen dacia infiniti cadillac chevrolet
dubai sharjah ajman jumeirah deira marina london paris berlin istanbul antalya batumi yerevan moscow almaty astana bali phuket secret visa mastercard wise stripe binance bitcoin excel word outlook windows android linux
solaris camry corolla creta sportage sorento rio octavia rapid polo tiguan passat focus duster sandero almera qashqai juke granta vesta niva elantra sonata cerato picanto tucson accent civic accord
emaar damac nakheel aldar sobha airbnb booking uber careem wolt glovo ozon wildberries avito instagram facebook youtube tiktok linkedin threads zara nike adidas puma lego ikea""".split())
# имена, которые попали в список обычных английских слов
MORE = set("""marco hugo heinrich hans klaus giovanni kumar patel gupta brenda vanessa veronica tiffany tracy trevor wayne wendy zach nick mike steve dave jim bob tony jeff greg chris matt josh jenny kate katie lucy molly phil rick ron sam sally
ted tina vincent vladimir fernando friedrich francois jacques henri marcel ingrid sylvia monica gabrielle denise derek craig dennis dylan ethan evan gavin graham howard hugh ivan joanna johan karl ken kim kyle lauren leonard leslie louis lynn
malcolm marcus marian marilyn maurice neil nigel norman oscar oswald pauline philip philippe ralph randy raul roberto rodrigo ross roy russell sebastian sergio sheila sidney simon stuart suzanne sylvester tanya teresa todd vivian wendy yvonne zachary
andre antonio ashraf bilal dmitri farah fiona giulia hamid imran jamal karim kamal khalil mahmoud nadia nasser omar osama rania rashid salman samir tariq yasmin zainab""".split())
# европейские имена, которые словарь считает обычными словами: человек только вместе с фамилией или по подсказке рядом
GIVEN = set("""abby abdullah abraham ada adele adrian agnes ahmad aidan alan albert alberto alejandro alex alexander alexandra alexis alfred alice alicia alison allison alvin amelia amir anders andreas andy angela angelina angelo anita anne annie anton archie arnold audrey austin barry
beatrice becky ben benedict bernard beth bianca billy bobby boris brad bradley brendan bret brett bridget bruce bruno bryce byron caitlin caleb calvin cameron carla carlo caroline carrie cassandra catherine cathy cecil charlie charlotte chelsea chloe cindy claire clara clarence claudia claudio clayton clement clifford clive
clyde colin colleen connor conor conrad corey cornelius courtney craig cristina curtis cyril cyrus damian damien damon daniels danielle danny darren darryl davey dean debbie debra derrick desmond diana diego dirk dmitry dominic donald dorothy doris doug duncan dustin dwayne dwight eddie edgar edith edmund edna eduardo edwin eileen elaine eleanor elena elias
elijah eliot elisa eliza ellen ellie elliot elliott elsa elvis emily emmanuel enrique erica erin ernest ernesto esther ethel eugene eva evan evans evelyn ezra felicity felipe felix ferdinand fernandez fiona fletcher florence floyd francis francisco franco frank franklin franz fraser fred freddie frederick gabriel gareth gemma geoff geoffrey gerard gilbert giles gillian gina glen glenn gordon
greta gwen hannah harriet harry harvey hazel hector helena henrik herbert herman hermann hilary hillary hubert hugh ian ira irene isaac isabel isabella isabelle jackie jaime jake jamie jane jared jasmine jasper javier jeanne jennie jeremiah jerome jesse jessie jill jimmy joanne joaquin joel johann johnny jon jonah jonas jorge josephine joy juan jude judy julia julian
juliet julio julius justin kathryn kathy kay keith kelvin kendall kenneth kenny kirk kristen kristin kurt kylie lambert larissa laurence laurent laurie leah lena leonardo leroy liam lindsay lionel lloyd lorenzo loretta lorraine louis louisa louise lucas lucia ludwig luis luke lydia mackenzie maddie madeleine maggie magnus manuel marc margaret margarita marianne mario marion marta martin marvin matilda matteo
maureen maxine maxwell megan melanie melvin meredith mia michel michele mikhail miles miranda miriam mitchell mohammad monique morgan murray naomi natalie natasha nate nathaniel neville nicholas nicola nicolas nina noel nora norma olga oliver olivier otto pablo paige pascal patty paula paulo pedro penelope perry pete philipp phoebe phyllis precious quentin rafael rahul raphael raymond rebecca reginald rene renee
ricardo richie rita rob robbie roberta roderick rodney rodriguez roland rolf ronnie rosa rosalind rosemarie rosemary roxanne rupert sabrina sami samson sandy sasha saul sebastian selina serena seth shane sharif shaun shawn sheldon shelley sherry sidney simone sonia sophie spencer stacey stanley stella stephan stephens stevie stewart sue sylvie tamara tatiana ted terence terri thea theo theodore theresa tobias toby tomas
tommy tracey travis trent tristan troy tyrone ursula valentine valerie vera vicky vince virgil vivien wade wallace walter warren wesley wilfred willie winston xavier yvette zack""".split())
ORG = set("""group company corp inc ltd llc llp gmbh fze fzco fzc dmcc plc ag sa srl spa bv nv oy ab as trading holding holdings hotel hotels resort residence residences tower towers building street st road rd avenue ave lane drive boulevard square court
beach bay marina hills park gardens garden mall center centre club clinic hospital school university college institute bank city district airport port station bridge island islands lake river mountain view plaza house villas villa apartments properties property
real estate services service solutions systems studio restaurant cafe bar shop store market award awards cup festival church mosque street theatre museum foundation association agency media logistics travel tours pro plus max mini air edition day days week
logistics shipping freight cargo industries international global technologies technology tech design consulting partners capital ventures insurance motors auto cars foods pharma medical dental salon spa""".split())
CUE = re.compile(r"(?i)(?<![^\W\d_])(?:у|от|к|с|со|для|зовут|это|гость|гостя|клиент\w*|менеджер\w*|партн[её]р\w*|коллег\w*|агент\w*|водител\w*|брокер\w*|спросите?|спрашивать|написать|напишите|позвонить|ask|from|by|with|is|am|dear|hi|hello|assistant|assigned(?: to)?|technician|техник\w*|мастер\w*|девушк\w*|няня|няню|няни|няне|курьер\w*|сантехник\w*|электрик\w*|горничн\w*|уборщиц\w*|ресепшн\w*|мистер\w*|мадам|мисс|миссис|мастеру|наш\w*|manager|driver|agent|guest|client|mr|mrs|ms|dr|call|contact|tell|thanks|regards|cc)\.?,?[ \u00a0]$")
PERSON = re.compile(r"(?i)(?<![^\W\d_])(?:менеджер\w*|клиент\w*|гост[ьяюи]\w*|агент\w*|водител\w*|брокер\w*|арендатор\w*|собственник\w*|владел\w+|партн[её]р\w*|директор\w*|зовут|manager|driver|agent|guest|tenant|landlord|owner|client|mr|mrs|ms|dr)\.?,?:?[ \u00a0]$")
AFTER = re.compile(r"(?i)[ \u00a0](?:говор\w+|сказал\w*|пиш\w+|написал\w*|взял\w*|жд[её]т\w*|прос\w+|хоч\w+|приед\w+|приехал\w*|будет|подтвердил\w*|ответил\w*|отправил\w*|прислал\w*|забер\w+|звонил\w*|himself|herself|said|says|wrote|replied|asked|asks|confirms|confirmed|wants|will|called|paid|sent|arrives)\b")
PLACES = re.compile(r"\b(?:Jebel Ali|Mina Jebel Ali|Bandar Abbas|Sheikh Zayed(?: Road)?|Sheikh Mohammed Bin Rashid(?: Boulevard)?|Ras Al Khaimah|Umm Suqeim|Khalifa City|Burj Khalifa|San Francisco|Santa Maria|Saint Petersburg|St\.? Petersburg|Port Said|Ho Chi Minh City|Abu Dhabi)\b")
L = r"[^\W\d_]"
TOK = re.compile(rf"(?<![\w@./&-]){L}+(?:['’-]{L}+)*(?![\w@]|\.\w)")
PART = set("van von der den de la di da dos del bin ibn al el le ter zu".split())
CAPS = re.compile(r"(?<![\w-])[A-Z]{3,}, [A-Z][a-z]{2,}(?![\w-])")
U = r"[A-ZÀ-ÖØ-ÞĂĄĆČĎĐĘĚĞİĹŁŃŇŐŘŚŞŠȘŤŢȚŮŰŹŻŽÇ]"
N1 = rf"(?:{U}['’])?{U}{L}+(?:['’-]{L}+)*"
PATR = re.compile(rf"(?<![\w@./-])(?P<a>(?:{N1} )?[A-Z][a-z]+ (?:[A-Z][a-z]+(?:ovich|evich|ovna|evna|yevich|yevna|ichna)|[A-Z][a-z]+ (?:ogly|oglu|kyzy|kizi|uly|ugli|qizi))(?: {N1})?)(?![\w@])")      # Egor Vladimirovich Zaitsev
INITIAL = re.compile(rf"(?<![\w@.-])(?P<a>(?:{U}\. ?){{1,2}}{N1})(?![\w@])")      # D.M. Reyes, N. Lupașcu
TITLE_BEFORE = re.compile(rf"(?<![\w-])(?i:мистер\w*|мадам|мисс|миссис|usta|doamn[ae]i?|domnul(?:ui)?|sayın|г-н\w*|г-ж\w*|господин\w*|госпож\w*) (?P<a>{N1}(?: {N1})?)(?![\w@])")
TITLE_AFTER = re.compile(rf"(?<![\w@./-])(?P<a>(?:{N1}|[А-ЯЁ][а-яё]{{2,}})(?: (?:{N1}|[А-ЯЁ][а-яё]{{2,}}))?)[ -](?i:bey|hanım|hanim|hanum|hoca|abi|ağabey|abla|usta|aka|opa|бей|ханым|ханум|ака|опа|апа|эфенди|байке|эже|агай|апай|ага)(?!\w)")
NOT_TITLED = set("да нет добрый день вечер утро привет здравствуйте спасибо сэр мадам хорошо ладно понял рахмат салам".split())
FAMILY = re.compile(rf"(?<![\w-])(?:(?i:семь[яюиеё]й?|family) (?P<a>{N1})|(?P<b>{N1}) family)(?![\w@])")
VOCATIVE = re.compile(rf"(?m)(?:^|[:.!?] )(?P<a>{N1}), (?=[а-яё])")      # Ümit, заберите
TR = str.maketrans("øłđıæœßðþ", "oldiaosdt")


def fold(w):
    return "".join(c for c in unicodedata.normalize("NFKD", w.lower()) if not unicodedata.combining(c)).translate(TR)


@lru_cache(None)
def table():
    p = Path(__file__).parent / "data" / "latin_names.txt.gz"
    return {w: int(n) for w, n in (x.split() for x in gzip.open(p, "rt", encoding="utf-8").read().split("\n"))}


@lru_cache(None)
def level(w):
    """3: частое имя; 2: имя, но ещё и английское слово; 1: редкое имя; 0: фамилия или незнакомое слово; -1: обычное слово."""
    from .intl import common
    w = fold(w).replace("'", "").replace("’", "")
    n = table().get(w)
    if w in BRAND or w in ORG:
        return -1
    if n == 2:
        return 2 if w in WORDS or len(w) < 4 else 3
    if w in GIVEN:
        return 2
    if w in EN or w in MORE:
        return 2 if w in WORDS else 3
    if w in common():
        return 0 if n == 0 else -1
    return n or 0


def find(text):
    out = []
    if not re.search("[A-Za-zÀ-ž]{3}", text):
        return out
    toks = [m for m in TOK.finditer(text) if not re.search("[А-Яа-яЁё]", m[0])]
    i = 0
    while i < len(toks):
        if not toks[i][0][0].isupper() or len(toks[i][0]) < 2:
            i += 1
            continue
        j = i
        while j + 1 < len(toks) and j - i < 5 and text[toks[j].end():toks[j + 1].start()] in (" ", "\u00a0") and (toks[j + 1][0][0].isupper() or toks[j + 1][0] in PART):
            j += 1
        while toks[j][0] in PART:
            j -= 1
        run = toks[i:j + 1]
        i = j + 1
        if any(fold(m[0]) in ORG for m in run) or text[run[0].start() - 1:run[0].start()] in ("«", '"', "“") and len(run) == 1:
            continue
        ks = [level(m[0].split("-")[0]) for m in run]
        good = [x for x, k in enumerate(ks) if k > 0]
        if not good and not (len(run) > 1 and min(ks) >= 0):
            continue
        while len(run) > 1 and ks[0] == -1:   # «Dear Giorgi», «Flight Hannes Weber»
            run, ks = run[1:], ks[1:]
        while len(run) > 1 and ks[-1] == -1 and run[-1][0] not in PART and not (ks[-2] > 0 and len(run[-1][0]) < 4 and run[-1][0].istitle() and fold(run[-1][0]) not in BRAND | ORG):   # Kevin Fu
            run, ks = run[:-1], ks[:-1]
        a, b = run[0].start(), run[-1].end()
        big = [m for m, k in zip(run, ks) if (k >= 0 or m is run[-1]) and m[0] not in PART]
        if len(big) > 1 and (max(ks) >= 2 or ks[0] == 1 or ks[-1] == 1 and min(ks) >= 0) and not all(m[0].isupper() and len(m[0]) < 4 for m in big):
            out.append(Span(a, b, "ФИО", 52, max(ks) == 3))
        elif len(big) > 1 and min(ks) >= 0 and PERSON.search(text[max(0, a - 16):a]):   # «менеджер Çağla Yıldırım»: имени нет в списке, но сказано, кто это
            out.append(Span(a, b, "ФИО", 50, False))
        elif len(run) == 1 and (ks[0] == 3 or ks[0] in (1, 2) and not run[0][0].isupper() and (CUE.search(text[max(0, a - 16):a]) or AFTER.match(text, b))):
            out.append(Span(a, b, "ФИО", 44, False))
    for rx, p in ((PATR, 54), (INITIAL, 53), (TITLE_BEFORE, 53), (TITLE_AFTER, 53)):
        for m in rx.finditer(text):
            ws = re.findall(r"[^\W\d_]{3,}", m["a"])
            if ws and not any(fold(w) in BRAND | ORG or level(w) < 0 and p == 53 for w in ws if w.isascii()) and not any(w.lower() in NOT_TITLED for w in ws):
                out.append(Span(m.start("a"), m.end() if text[m.end("a"):m.end("a") + 1] == "-" else m.end("a"), "ФИО", p, p == 54))      # Юсуф-бей целиком
    for m in FAMILY.finditer(text):
        g = "a" if m["a"] else "b"
        if fold(m[g]) not in ORG | BRAND and m[g].lower() not in ("the", "our", "happy", "whole"):
            out.append(Span(m.start(g), m.end(g), "ФИО", 53, False))
    for m in VOCATIVE.finditer(text):
        if level(m["a"]) > 0:
            out.append(Span(m.start("a"), m.end("a"), "ФИО", 45, False))
    places = [(m.start(), m.end()) for m in PLACES.finditer(text)]
    out = [s for s in out if not any(a <= s.start and s.stop <= b for a, b in places)]
    for m in CAPS.finditer(text):   # SCHULTE, Heinrich
        if level(m[0].split(", ")[1]) > 0 or fold(m[0].split(", ")[1]) in table():
            out.append(Span(m.start(), m.end(), "ФИО", 53, False))
    return out
