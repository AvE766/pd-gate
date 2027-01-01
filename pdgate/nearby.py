"""ОАЭ, Турция и СНГ: номера по подписи рядом, по шапке колонки и по стране документа; улицы без слова «улица»."""
import re

from .morph import info
from .rules import Span
from .uae import MONEY

# --- Молдова, Узбекистан, Кавказ, Турция ---------------------------------------
RW = r"[A-ZĂÂÎȘŞȚŢ][\wăâîșşțţ'’-]*"
NO_UNIT = (r"(?![\w%:]|[.,]\d| ?(?:руб|₽|р\.|тыс|час|мин|дн|день|шт|лет|год|числ|м²|раз|чел|месяц|недел|кг|млн|процент|лари|драм|манат|сом|тенге|лир|"
           r"январ|феврал|март|апрел|ма[йя]|июн|июл|август|сентябр|октябр|ноябр|декабр))")
ETC = r"(?:,? (?:кв\.?|квартира|под[ъь]езд|офис|этаж|корпус|к\.) ?\d{1,4}|,? \d{1,4}(?:-?й)? (?:под[ъь]езд|этаж|кв)(?![а-яё])\.?){0,4}"
STREETS = (r"(?:Чуй|Женис|Тауелсиздик|Достык|Аба[йя]|Сейфуллина?|Манаса?|Токтогула?|Ибраимова|Ататюрка?|Навои|Амира? Темура?|Мустакиллик|Буюк Ипак Йули|Бун[её]дкор|Рудаки|Исмоили? Сомони|Фирдавси|Айни|Низами|Нефтчиляр|"
           r"Туманяна?|Комитаса?|Баграмяна?|Маштоца?|Абовяна?|Лусаворича|Шахумяна|Руставели|Чавчавадзе|Агмашенебели|Пекини?|Важа-Пшавела|Костава|Махтумкули|Битарап|Гарашсызлык|Штефан чел Маре|Мирча чел Бэтрын|Дачия|Алба Юлия)")
ADDR = [re.compile(x) for x in (
    rf"(?<![\w-])(?:(?:mun|or|s|sat|com|r-nul)\.? ?{RW}(?: {RW})?, ?)?(?i:str|strada|bd|bul|bulevardul|șos|sos|șoseaua|stradela)\.? {RW}(?: {RW}){{0,3}},? (?:nr\.? ?)?\d{{1,3}}(?:/\d{{1,3}})?[A-Za-z]?(?![\w:])(?:,? (?:ap|of|sc|et|bl|cab|bir)\.? ?\d{{1,4}}){{0,4}}(?:, ?(?:mun|or)\. ?{RW})?",
    r"(?<![\w-])(?:[A-Z][\w'’ʻ‘-]+(?:[ -]\d{1,2})?(?: (?:tumani|shahri|ko['’ʻ‘]?chasi|mahallasi|massivi|MFY))?, ?){1,5}\d{1,4}[A-Za-z]?-? ?(?:uy|dom)(?!\w)(?:, ?\d{1,4}-? ?(?:xonadon|kvartira|kv))?",
    r"(?<![\w-])[А-ЯЁ][а-яё]{3,}(?:-\d{1,2})?,? \d{1,2}[а-я]?-\d{1,3}[а-я]?-\d{1,3}(?![\w-]|[.:]\d)",      # Чиланзар 9-12-48
    r"(?<![\w-])(?:[А-ЯЁ][а-яё-]+, ?)?\d{1,3}[А-Яа-я]?(?:-?й)? (?:мкр|микрорайон|кв-л|квартал)\.?,? (?:д\. ?|дом )?\d{1,3}[а-я]?-\d{1,4}(?![\w-])",      # 29А мкр, 118-36
    rf"(?i)(?<![\w-])(?:[а-яё-]+ ){{1,2}}(?:к[оеу]ч[аое]с[иу]|к[оеу]шеси|бульвары|проспекти|дангылы|сокак|джаддеси|махаллеси|хиебаны),? (?:дом |д\. ?)?\d{{1,4}}[а-я]?(?:/\d{{1,3}})?{NO_UNIT}{ETC}",
    rf"(?<![\w-])(?:ул|пр|пер|бул)\. ?(?:[А-ЯЁ]\. ?){{1,2}}[А-ЯЁ][а-яё-]+,? (?:д\. ?)?\d{{1,3}}[а-я]?(?:/\d{{1,3}})?{NO_UNIT}{ETC}",      # ул. С. Туркменбаши 18
    rf"(?<![\w-])[А-ЯЁ][а-яё]+(?:дзе|швили|янца?|яца?|уни|ани),? \d{{1,3}}[а-я]?(?:/\d{{1,3}})?{NO_UNIT}{ETC}",      # Абашидзе 45
    rf"(?:(?<=склад )|(?<=адрес )|(?<=[Нн]а )|(?<=дом )|(?<=офис ))[А-ЯЁ][а-яё]+ян[а]? \d{{1,3}}[а-я]?(?:/\d{{1,3}})?{NO_UNIT}{ETC}",
    rf"(?<![\w-]){STREETS},? (?:д\. ?|дом )?\d{{1,3}}[а-я]?(?:[/-]\d{{1,4}})?{NO_UNIT}{ETC}")]

# --- номера по шапке колонки и по подписи рядом ----------------------------------
PHONE_COL = re.compile(r"(?i)\bтел|phone|mobil|\bмоб|whats|контакт|contact|связь|raqam|\btel\b|\bgsm\b|ватсап|вотсап")
PLATE_COL = re.compile(r"(?i)\bplates?\b|plaka|гос\.? ?номер|^(?:машина|авто|автомобиль|vehicle|car)$|номер (?:авто|машин)|davlat raqami")
LICENCE = re.compile(r"(?i)licen[cs]e|\bbuletin\b|водит\w* удост|\bправа\b|\bву\b|ehliyet|permis")
BAD_COL = re.compile(r"(?i)заказ|артикул|код|сч[её]т|№|order|invoice|трек|инн|sku")
CELL_PHONE = re.compile(r"(?<![\d\w-])[+(]?\d(?:[ ()-]{0,2}\d){6,12}(?![\d\w-])")
PHONE_WORD = re.compile(r"(?i)\bтел|phone|\bмоб|звон|набер|whats|ватсап|вотсап|\bномер (?:сын|доч|муж|жен|мам|пап|брат|сестр|сосед|клиент|водит|мастер)\w*|\bего номер|е[её] номер|contact|call ")
NOT_PHONE = re.compile(r"(?i)\bинн|\bиин|паспорт|заказ|сч[её]т|полис|договор|₽|руб|сумм")
ZERO = re.compile(r"(?<![\d\w+.,/№#*-])(?:0\d{8,9}|0 ?\(\d{3}\) ?\d{3}[ -]?\d\d[ -]?\d\d|0 \d{3} \d{3} \d\d \d\d|0\d{3} \d{3} \d\d \d\d|\(0\d{2,3}\) ?\d{2,3}[ -]\d\d[ -]\d\d(?:[ -]\d\d)?|8 0?\d{2,4} \d\d-\d\d-\d\d|8 ?6[1-5] ?\d{6})(?![\d\w-]|[.,]\d)")
NOT_ZERO = re.compile(r"(?i)(?:\bбик|\bчек|заказ|артикул|\bарт|трек|накладн|\bкод|штрих|сч[её]т|invoice|order|\bref|серийн|парти|№|\bno|sku|batch|lot|\bid)\w*\.?[ :№#]*$")
NEAR_PHONE = re.compile(r"(?<![\d\w+.,/№#-])(?:\d{9,10}|\d{2}(?: \d{2}){3}|\d \d{2} \d{2} \d{2})(?![\d\w-]|[.,:]\d| \d)")
NEAR = [(re.compile(rf"(?i:{w})(?![а-яёa-z])[^\d]{{0,{n}}}?(?<![\w.,/-])(?P<a>{v})(?![\w-]|[.,/]\d)"), t) for w, v, t, n in (   # подпись, номер, метка, сколько знаков между ними
    (r"\b(?:iin|idno|vergi(?: no)?|tax (?:id|number))", r"\d{8,14}", "ИНН", 45),
    (r"\b(?:idnp|uid|personal (?:no|number|id)|личн\w+ номер\w*|соц\w*\.? ?(?:карт\w*|услуг)|հծհ|id)", r"[A-Z]{0,2}\d{9,13}", "ПАСПОРТ", 26),
    (r"\b(?:file (?:no|number)|вид\w* на жительство|виз[аыу]|visa)", r"\d{3}/\d{4}/\d{1,2}/\d{5,8}", "ПАСПОРТ", 30),
    (r"\b(?:licen[cs]e|buletin\w*|permis\w*|права|ehliyet)", r"[A-ZА-Я]{0,2} ?\d{6,9}", "ПАСПОРТ", 20),
    (r"сч[её]т\w*|р/с|h/r|\baccount\b", r"\d{12,20}", "СЧЕТ", 55))]
WHOLE = [   # узнаётся сам по себе
    (re.compile(r"(?<![\w-])[A-ZА-Я]{1,2} ?\d{6,8}(?= ?\((?:старые |новые )?(?:права|паспорт|id))"), "ПАСПОРТ", 88),
    (re.compile(r"(?<![\d\w-])2\d{19}(?![\d\w-])"), "СЧЕТ", 89),      # Узбекистан, Туркменистан
    (re.compile(r"(?<![\d\w-])9\d{3}(?:[ -]\d{4}){3}(?![\d\w-])"), "КАРТА", 90),      # Элкарт, Корти милли
    (re.compile(r"(?<![\d\w])784[ -]\d{4}[ -]\d{7}[ -]?\d(?!\d)"), "ПАСПОРТ", 91),
    (re.compile(r"(?<![\w-])784-\d{2}-\d{7}-\d{2}(?![\w-])"), "ПОЛИС", 91),
    (re.compile(r"(?<![\d\w])\d(?: \d){8,19}(?![\d\w]| \d)"), "СЛОВАРЬ", 75)]      # номер диктуют по одной цифре
BY = re.compile(r"(?<![\w-])[АВСЕНКМРОТХ]{2} ?\d{7}(?![\w-])")      # паспорт Беларуси русскими буквами
PIN14 = re.compile(r"(?<![\d\w-])[1-6](?:0[1-9]|[12]\d|3[01])(?:0[1-9]|1[0-2])\d{9}(?![\d\w-])")      # личный номер Узбекистана и Кыргызстана: пол и дата рождения внутри
SHORT_PLATE = re.compile(r"(?i:номер\w*|машин\w*) (?P<a>[АВЕКМНОРСТУХ] \d{3} [АВЕКМНОРСТУХ]{2})(?![\w-]| \d)")
YEAR_DAY = re.compile(r"(?i)(?<![\d.])(?:19[3-9]\d|200\d) ?(?:г\.?|год[а]?)?,? \d{1,2} (?:январ|феврал|март|апрел|ма[йя]|июн|июл|август|сентябр|октябр|ноябр|декабр)[а-я]*")
IDNP = re.compile(r"(?<![\d\w-])(?:20\d{11}|10[012]\d{10})(?![\d\w-])")
MOLDOVA = re.compile(r"(?i)idnp|idno|кишин|chi[sș]in|молдов|moldov|\bmdl\b|бельц|b[aă]l[tț]i|\+373")
TURKMEN = re.compile(r"(?i)\+?993[ -]?\d|ашхабад|туркмен|манат|ashgabat")
POLICY_NEAR = re.compile(r"(?i)полис|страхов|insurance|\bcard no|member|\bдмс\b|\bосмс\b|\bdha\b|\bдха\b|sigorta|policy|каско|осаго")
POLICY = re.compile(r"(?<![\w/-])(?:[A-ZА-Я]{1,5}\d{0,4}[-/ ](?:[A-ZА-Я]{1,5}[-/ ])?(?:\d{1,4}[-/ ]){0,3}\d{3,12}(?:[-/]\d{1,4})?|\d{2,4} \d{3} \d{3,4})(?![\w/-])")
CAR_CELL = re.compile(r"(?=.*\d.*\d)(?=.*[A-ZА-ЯЁ])[A-ZА-ЯЁ\d][A-ZА-ЯЁ\d -]{3,11}")
LIC_CELL = re.compile(r"(?:[A-Z]{2} )?(?:[A-ZА-Я\d]{0,3} ?\d{5,10}|\d{2}[A-Z]{2}\d{5})")


def people(text, hint_at, seg_start):
    """Колонка с людьми, имена латиницей: «Otabek (grill)», «GURPREET SINGH»."""
    from .latin import BRAND, ORG, fold, level
    from .names import FIO_HEAD, NOT_HEAD
    out = []
    for m in re.finditer(r"(?m)^(?P<a>[^\W\d_а-яё][\w'’.-]+(?: [^\W\d_а-яё][\w'’.-]*){0,3})(?= \(|(?: (?:aka|opa|bey|hanım|hoca|usta))?$)", text):
        h = hint_at(m.start())
        if not h or seg_start(m.start()) != m.start() or not FIO_HEAD.search(h) or NOT_HEAD.search(h):
            continue
        ws = m["a"].split()
        ks = [level(w) for w in ws if len(w) > 1]
        if any(fold(w) in BRAND | ORG for w in ws) or not ks or min(ks) < 0 or len(ws) == 1 and ks[0] < 1 and not re.match(" (?:aka|opa|bey|usta|hoca)", text[m.end():]):
            continue
        out.append(Span(m.start(), m.end("a"), "ФИО", 56, False))
    return out


def find(text, hint_at, seg_start):
    out = []
    add = lambda a, b, t, p: out.append(Span(a, b, t, p, False))
    for rx in ADDR:
        for m in rx.finditer(text):
            w = re.match(r"[А-ЯЁ][а-яё]+(?= \d+[а-я]?-\d+[а-я]?-)", m[0])
            if w and info(w[0])["known"] and not info(w[0])["geo"]:      # «Скидка 15-20-30»
                continue
            add(m.start(), m.start() + len(m[0].rstrip(" ,.")), "АДРЕС", 72)
    for m in re.finditer(r"(?m)^[^\n]{5,60}$", text):   # ячейка целиком
        h = hint_at(m.start())
        if not h or seg_start(m.start()) != m.start():
            continue
        s = m[0].strip()
        a = m.start() + m[0].index(s)
        if PHONE_COL.search(h):
            for x in CELL_PHONE.finditer(s):
                if len(set(re.sub(r"\D", "", x[0]))) > 2:
                    add(a + x.start(), a + x.end(), "ТЕЛЕФОН", 77)
        if PLATE_COL.search(h) and CAR_CELL.fullmatch(s):
            add(a, a + len(s), "ГОСНОМЕР", 79)
        if LICENCE.search(h) and LIC_CELL.fullmatch(s):
            add(a, a + len(s), "ПАСПОРТ", 93)
    for m in ZERO.finditer(text):
        if len(set(re.sub(r"\D", "", m[0]))) > 2 and not NOT_ZERO.search(text[max(0, m.start() - 22):m.start()]) and not BAD_COL.search(hint_at(m.start())):
            add(m.start(), m.end(), "ТЕЛЕФОН", 74)
    turkmen = TURKMEN.search(text)
    for m in NEAR_PHONE.finditer(text):
        back = text[max(0, m.start() - 45):m.start()]
        if PHONE_WORD.search(back) and not NOT_PHONE.search(back[-25:]) and not MONEY.match(text, m.end()) or turkmen and re.fullmatch(r"6[1-5](?: \d\d){3}", m[0]):
            add(m.start(), m.end(), "ТЕЛЕФОН", 61)
    for rx, t in NEAR:
        for m in rx.finditer(text):
            add(m.start("a"), m.end("a"), t, 73)
    for rx, t, p in WHOLE:
        for m in rx.finditer(text):
            add(m.start(), m.end(), t, p)
    for rx, t, p in ((BY, "ПАСПОРТ", 71), (PIN14, "ПАСПОРТ", 74), (YEAR_DAY, "ДАТА_РОЖД", 62)):
        for m in rx.finditer(text):
            add(m.start(), m.end(), t, p)
    for m in SHORT_PLATE.finditer(text):
        add(m.start("a"), m.end("a"), "ГОСНОМЕР", 80)
    if MOLDOVA.search(text):
        for m in IDNP.finditer(text):
            add(m.start(), m.end(), "ПАСПОРТ" if m[0][0] == "2" else "ИНН", 88)
    for m in POLICY.finditer(text):
        if len(re.sub(r"\D", "", m[0])) > 5 and POLICY_NEAR.search(text[max(0, m.start() - 45):m.start()] + " " + hint_at(m.start())):
            add(m.start(), m.end(), "ПОЛИС", 89)
    return out
