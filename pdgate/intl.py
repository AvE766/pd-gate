"""Слой 4: международные договоры. Компании, иностранные имена, паспорта, лицензии, IBAN, адреса.

Работает поверх слоёв 1 и 2, когда включён тщательный режим (PDF или клиент с пометкой «прятать компании»).
"""
import gzip
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from . import pii
from .rules import Span, digits

U = "A-ZÀ-ÖØ-ÞĀĂĄĆČĎĐĒĖĘĚĞĢĪİĶŁĹĻĽŃŅŇŌŐŒŔŘŚŞŠŢŤŪŮŰŲŴŶŸŹŻŽÕÄÖÜА-ЯЁ"
W = r"[^\W\d_]"
CAP = rf"[{U}](?:{W}|['’‘\-‐‑](?={W}))*\.?"
S1 = r"(?:[ \u00a0\n]{1,2})"
FORMS = (r"D\.?M\.?C\.?C\.?(?!\s+(?:Authority|Free|Rules|Company|Employ|Regul|Law)|-\d)|DMCEST|F\.?Z\.?\s?C\.?O\.?|F\.?Z\.?\s?E\.?|F\.?Z\.?[ -]?L\.?L\.?C\.?|L\.?\s?L\.?\s?C\.?(?:\s?-?\s?F\.?Z\.?)?|L\.?L\.?P\.?|"
         r"L[Tt][Dd]\.?|L(?:imited|IMITED)(?!\s+(?:[Ll]iability|to))|I[Nn][Cc]\.?|I(?:ncorporated|NCORPORATED)|C[Oo][Rr][Pp]\.?|C(?:orporation|ORPORATION)|G[Mm][Bb][Hh](?:\s?&\s?Co\.?\s?KG)?|AG|KG|SE|AB|OÜ|OU|O[Yy][Jj]?|AS|A/S|ApS|"
         r"S\.?\s?[rR]\.?\s?[lL]\.?|S\.?p\.?A\.?|S\.?A\.?(?:R\.?L\.?|S\.?)?|SAS|SARL|B\.?V\.?|N\.?V\.?|P[Ll][Cc]\.?|P\.?J\.?S\.?C\.?|JSC|OJSC|CJSC|P[Tt][Ee]\.?(?:\s?L[Tt][Dd]\.?)?|P[Vv][Tt]\.?(?:\s?L[Tt][Dd]\.?)?|Sp\.\s?z\s?o\.?o\.?|"
         r"SIA|UAB|ООО|АО|ПАО|ЗАО|ТОО")
END = r"(?![^\W_])(?!-\d)"
JOIN = rf"(?:(?:{S1}|[ ]?[-–&+/][ ]?|,[ ])(?:(?:&|and|of|de|du|la|et|und|och|ja|и)[ ])?)"
CORE = rf"[«\"“”„]?(?:[{U}\d][\w&'’.\-]*)(?:{JOIN}[{U}\d&(][\w&'’.\-]*\)?){{0,6}}[»\"“”]?"
FIRM = re.compile(rf"(?<![\w@.-])(?P<core>{CORE}),?{S1}?[(]?(?P<form>{FORMS})[)]?{END}")
FIRM_PRE = re.compile(rf"(?<![\w@.-])(?P<form>OÜ|OU|AS|AB|SIA|UAB|Oy|JSC|PJSC|OJSC|CJSC|LLC|OOO|S\.?r\.?l\.?){S1}(?P<core>[«\"“”„]?[{U}][\w&'’\-]+(?:[ ][{U}][\w&'’\-]+){{0,3}}[»\"“”]?)")
RUFORM = (r"(?:[Аа]втономн\w+ некоммерческ\w+ организаци\w+|[Кк]рестьянск\w+ хозяйств\w+(?: ООО)?|(?:ООО|[Оо]бществ\w+ с ограниченной ответственностью)\s+(?:ЧОО|ЧОП|[Чч]астн\w+ охранн\w+ \w+)|[Кк]рестьянск\w+\s+\(?фермерск\w+\)?\s+хозяйств\w+|(?:[Чч]астн\w+\s+)?(?:[Пп]роизводственн\w+\s+)?(?:[Уу]нитарн\w+\s+)?[Пп]редприяти\w+|ЧП|ПУП|ЧУП|ЧТУП|УП|ОДО|О[Сс]ОО|ЧОО|ЧОП|МЧЖ|ООО|[OО0]{3}|ОАО|ЗАО|ПАО|АО|НАО|АНО|НКО|ТОО|ИП|КФХ|ГУП|МУП|(?:[Оо]бществ\w+|ОБЩЕСТВ\w+)\s+(?:с|С)\s+(?:ограниченной|ОГРАНИЧЕННОЙ)\s+(?:ответственностью|ОТВЕТСТВЕННОСТЬЮ)|"
          r"(?:(?:[Пп]убличн|[Нн]епубличн|[Зз]акрыт|[Оо]ткрыт)\w+\s+)?(?:[Аа]кционерн\w+|АКЦИОНЕРН\w+)\s+(?:[Оо]бществ\w+|ОБЩЕСТВ\w+)|[Кк]омпани\w+|[Фф]ирм\w+)")
FIRM_RU = re.compile(rf"(?<!\w)(?P<form>{RUFORM}){S1}?[«\"“„](?P<core>[^»\"”“\n]{{1,80}}(?:\n[^»\"”“\n]{{1,60}})?)[»\"”“]")
FIRM_NEST = re.compile(rf"(?<!\w)(?P<form>{RUFORM}){S1}?«(?P<core>[^«»\n]{{1,60}}[\"“„][^«»\n\"”“]{{1,60}}[\"”“])»?")   # ООО «Студия кожи "Перламутр"»
FIRM_LATQ = re.compile(rf"(?<!\w)(?P<form>S\.?R\.?L\.?|S\.?A\.?|I\.?C\.?S\.?|LLC|LTD|SIA|UAB){S1}?[«\"“„](?P<core>[^»\"”“\n]{{1,60}})[»\"”“]")   # SRL «Casa Bunicilor»
FIRM_RU2 = re.compile(rf"(?<!\w)(?:ООО|[OО0]{{3}}|ОАО|ЗАО|ПАО|АО){S1}(?P<core>[{U}][\w-]+(?:[ -][{U}][\w-]+){{0,3}})")
FIRM_OCR = re.compile(rf"(?<!\w)(?:ООО|[OО0]{{3}}|ТОО|ЗАО|ОАО|ПАО)(?P<core>[А-ЯЁ][а-яё][^»\"”“\n]{{1,50}})[»\"”“]")   # скан потерял открывающую кавычку
BIZ = re.compile(rf"(?<![\w@.-])(?P<core>[{U}][\w'’-]+(?:(?:[ ]|[ ]?&[ ]?|[ ]and[ ])[{U}][\w'’-]+){{0,4}}[ ](?:Consultants|Consultancy|Consulting|Advocates|Partners|Associates|Holdings?|Auditors|Solicitors|Logistics|Trading|Group|Ventures|Capital|Investments?|Solutions|Technologies|Industries|Studios?|Agency|Insurance|Properties|Real Estate|Konsult|Grupp|Холдинг|Групп))(?!\w)")
LABEL_FIRM = re.compile(rf"(?im)(?:^|[|\n>(]|(?<=[ ]))(?:company name|trade name|trading name|legal name|name of (?:the )?company|entity name|name of entity|account name|beneficiary(?: name)?|account holder|bill to|sold to|ship to|supplier|vendor|licensee|issued to|"
                        rf"наименование(?: организации| компании)?|полное наименование|сокращ[её]нное наименование|фирменное наименование|получатель|плательщик|[äa]rinimi|f[öo]retagsnamn|firma)[ \t]*[:|\n][ \t|\n]*(?P<v>(?-i:[«\"“]?[{U}\d])[^\n|:;]{{1,70}})")
ROLES = set("""company client customer contractor agent principal seller buyer supplier provider consultant employer employee landlord tenant lessor lessee licensor licensee party parties borrower lender investor
shareholder shareholders founder director manager partner distributor vendor purchaser service services agreement contract territory products product goods confidential information recipient discloser disclosing receiving
commission effective date term fee fees project works deliverables premises loan property group affiliate affiliates business board chairman secretary representative broker carrier operator owner developer platform software
исполнитель заказчик клиент агент принципал продавец покупатель поставщик подрядчик арендатор арендодатель заимодавец займодавец заёмщик заемщик сторона стороны договор услуги товар компания общество работник работодатель
доверитель поверенный комитент комиссионер инвестор учредитель участник акционер лицензиар лицензиат соглашение поручение территория работы проект комиссия партнер партнёр принципала приложение
tellija töövõtja täitja müüja ostja leping osapool pool kunden leverantören uppdragsgivaren uppdragstagaren konsulten bolaget avtalet säljaren köparen parterna""".split())
LEFT = set("""the this that a an and or by between with to of for from in on at under upon as is are was were such each any all said our your its if when where whereas hereby represented signed dated agreement contract company client
customer contractor agent principal seller buyer supplier party name behalf stamp seal director mr mrs ms account beneficiary holder invoice bill issued re attn attention dear subject no nr licence license trade issue
между и с для от по в на за о об при компания общество договор стороны сторона""".split())
STATE = re.compile(r"\b(?:Bank|Authority|Ministry|Department|Court|Chamber|Centre for|Government|Municipality|University|Банк\w*|Сбербанк\w*|Pank|Banken|Bankas?|Swedbank|SEB|Nordea|Handelsbanken|LHV|Barclays|HSBC|Mashreq|Mashreqbank|NBD)\b", re.I)

TITLE = r"(?:Mr|Mrs|Ms|Miss|Mx|Dr|Prof|Eng|Sheikh|Sheikha|H\.?E|Sir|Messrs|Herr|Frau|Hr|Pr|M|Mme|Sig|Signora|Sr|Sra|härra|proua|MR|MRS|MS|DR)"
PART = r"(?:bin|bint|ibn|al|el|de|del|della|di|da|dos|van|von|der|den|le|la|af|zu|ter|y|Bin|Bint|Al|El)"
NAMEW = rf"(?:[{U}](?:{W}|['’‘\-‐‑](?={W}))+|[{U}]\.)"
PERSON = rf"{NAMEW}(?:{S1}(?:{PART}{S1}){{0,2}}{NAMEW}){{0,4}}"
MR = re.compile(rf"(?<!\w){TITLE}\.?{S1}(?P<v>{PERSON})")
BY = re.compile(rf"(?i:represented (?:herein )?by|in the person of|acting through|signed by|witnessed by|prepared by|approved by|attention|attn\.?|contact person|dear|(?:managing |general |sole )?director|manager|shareholder|chairman|secretary|authorised signatory|"
                rf"esindab|esindaja|juhatuse liige|företräds av|firmatecknare|verkställande direktör|kontaktperson|kontaktisik|allkirjastab|nimel|tootmisjuht|tegevjuht|projektijuht|raamatupidaja|konsult|projektledare|ansvarig|в лице|директора?|руководител\w+)[ ,:]{{1,3}}(?i:(?:is|on|är|its|the|its sole|juhatuse liige|director|manager|генерального директора|директора)[ ,]{{1,3}}){{0,3}}(?P<v>{PERSON})")
LABEL_MAN = re.compile(rf"(?m)(?:^|[|\n(]|(?<=[ ]))(?i:full name|name and surname|first names?|given names?|last name|family name|surname|middle name|patronymic|name|signatory|signature of|print name|holder|passenger|employee|nimi|eesnimi|perekonnanimi|namn|f[öo]rnamn|efternamn|ф\.?\s?и\.?\s?о\.?|фамилия|имя|отчество|подпись)"
                       rf"[ \t]*(?:\([^)\n]{{1,40}}\))?[ \t]*[:|\n_][ _\t|\n]*(?P<v>{PERSON})")

IBAN = re.compile(r"(?<![A-Za-z\d])[A-Z]{2}[ ]?\d{2}(?:[ \u00a0]?[A-Z\d]{4}){2,7}(?:[ \u00a0]?[A-Z\d]{1,3})?(?![A-Za-z\d])")
EID = re.compile(r"(?<!\d)784[ \-–]?\d{4}[ \-–]?\d{7}[ \-–]?\d(?!\d)")
CODE = r"(?=[A-Z\d\-/. ]*\d[A-Z\d\-/. ]*\d[A-Z\d\-/. ]*\d)[A-Z\d](?:[A-Z\d]|[\-/. ](?=[A-Z\d])){3,24}"
GLUE = r"(?:[ \t]*(?:\([^)\n]{1,40}\))?[ \t]*(?:(?i:is|on|nr\.?|no\.?|№|numbers?|numbri?g?a?|nummer|номер|series|seeria|серия|issued|certificate|code|kood|card|holder|with|under|registration|licen[cs]e|of [a-z]+|bearing|valid|tax)\b\.?|:|#|\||\n|,|_|-|\.)){0,7}[ \t]*"
START = re.compile(r"(?<!\w)(?:(?:Unit|Office|Suite|Flat|Apartment|Apt|Villa|Shop|Warehouse|Plot|Room|Level|Building|Conference Room|Townhouse|Penthouse)\b\.?[ ]?(?:No\.?:?|№)?[ ]?(?=[^,\n|]{0,14}\d)|\d{1,2}(?:st|nd|rd|th) [Ff]loor|[Оо]фис №?[ ]?\d|[Уу]часток №?[ ]?[A-Z\d])")
PASS = re.compile(rf"(?P<k>(?i:passport|паспорт\w*|passi|\bpass(?=\s?(?:nr|nummer|no))|emirates id|\beid\b|identity card|identification (?:no|number)|national id|\bid (?:card|no|number|kaart)|id-kaart\w*|isikukood\w*|personal (?:identification )?code|personnummer|driving licen[cs]e|residence (?:visa|permit)|visa (?:no|number)|удостоверени\w+|labou?r card|social security))\.?{GLUE}(?P<v>{CODE})(?![A-Za-z\d])")
REG = re.compile(rf"(?P<k>(?i:licen[cs]e|registration|registered (?:under|number|with)|reg\. ?(?:no|nr)|registry|register|registrikood\w*|reg\.? ?kood|organisationsnummer|лицензи\w+|свидетельств\w+|регистрационн\w+|org\.? ?(?:nr|no|nummer)|\btrn\b|\btrn(?=\d)|\bvat\b|\bkmkr\b|\bmoms\w*|tax (?:id|registration|identification|no|number)|\bcrn\b|company (?:no|number|code)|commercial register|\bhrb\b|\bкпп\b|\bокпо\b|\bmakani|tax registration|käibemaks\w*|kmkr|p\.? ?iva|partita iva|codice fiscale|siren|siret|handelsregister|\bust-?id\w*|рег\w*\.? ?(?:номер|№)|registration code|establishment (?:card|no|number)|member(?:ship)? no|\blei\b|\bduns\b|d-u-n-s)){GLUE}(?P<v>{CODE})(?![A-Za-z\d])")
ACC = re.compile(rf"(?P<k>(?i:account|a/c|acct|\bacc\b|konto\w*|bankgiro|plusgiro|sort code|р/с|к/с|\bсч[её]т\w*|расч[её]тн\w+ сч\w+)){GLUE}(?P<v>(?=(?:\D*\d){{6}})[A-Z\d](?:[A-Z\d]|[\- ](?=[A-Z\d])){{5,30}})(?![A-Za-z\d])")
SE_ID = re.compile(r"(?<![\d-])(?:19|20)?\d{6}[-+]\d{4}(?![\d-])")
EE_ID = re.compile(r"(?<!\d)[3-6]\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{4}(?!\d)")
MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|mai|okt|dets|juuni|juuli|m[äa]rts|aprill|jaanuar|veebruar|maj)[a-z]*\.?"
DAY = rf"(?:\d{{1,2}}(?:st|nd|rd|th)?[ .\-/]{{1,2}}(?:of )?(?:{MON}|\d{{1,2}})[ ,.\-/]{{1,2}}\d{{2,4}}|{MON} \d{{1,2}}(?:st|nd|rd|th)?,? \d{{4}}|\d{{4}}-\d{{2}}-\d{{2}})"
BORN = re.compile(rf"(?i)(?:birth|\bborn\b|\bd\.?o\.?b\.?\b|sünd\w*|född\w*|födelse\w*|рожд\w*|родил\w*|\bг\.?\s?р\b)[^\n\d|]{{0,25}}[|\n:]?[ \n|:]{{0,4}}(?P<v>{DAY})")
BORN2 = re.compile(rf"(?i)(?P<v>{DAY})(?=[ ,]*(?:\(?(?:date of birth|d\.?o\.?b|года рождения|г\.\s?р)))")
PHONE = re.compile(r"(?<![\d\w])(?:\+|00)[1-9]\d{0,3}(?:[ \u00a0.\-–/]{0,3}\(?\d{1,5}\)?){2,6}(?!\d)")
PHONE_L = re.compile(r"(?P<k>(?i:tel\b|phone|mobile|\bmob\b|\bcell|fax|telefon\w*|whatsapp|\bt\.|\bm\.|hotline))[ .:|\n]{0,4}(?:no\.?|number|nr\.?)?[ .:|\n]{0,3}(?P<v>\(?\+?\d(?:[ \u00a0.\-()/]{0,3}\d){5,14})")
SITE = re.compile(r"(?<![\w@.-])(?:https?://)?(?:www\.)?(?:[a-z\d](?:[a-z\d-]*[a-z\d])?\.)+(?:com|ae|ee|se|ru|org|net|io|co|uk|de|fr|it|eu|biz|info|me|app|ai|tech|club|pro|shop|dev|online|site|store|group|global|agency|рф|su|kz|by|ch|nl|no|fi|dk|es|pl|lv|lt|in|sg|hk|cn|md|ge|am|az|uz|kg|tj|cafe|example|test)(?:/[\w./?=&%#-]*)?(?![\w@])", re.I)
POBOX = re.compile(r"(?i)\bP\.? ?O\.? ?Box:?(?:[ ]no\.?)?[ \n]?\d{2,7}(?:,? ?(?:Dubai|Abu Dhabi|Sharjah|Ajman|Ras Al Khaimah|Fujairah)\b)?(?:,? ?(?:UAE|U\.A\.E\.?|United Arab Emirates)\b)?")
PLACE = r"(?:Dubai|Abu Dhabi|Sharjah|Ajman|UAE|U\.A\.E\.?|United Arab Emirates|England|United Kingdom|UK|Estonia|Eesti|Sweden|Sverige|Germany|Deutschland|France|Italy|Italia|Россия|РФ)"
ADDR = re.compile(rf"(?<!\w)(?:Unit|Office|Suite|Flat|Apartment|Apt\.?|Villa|Shop|Warehouse|Plot|Level|Floor|Room|Desk|Building|Bldg\.?)[ \n](?:No\.?[ ]?)?[A-Z]{{0,3}}-?\d[\w\-/]*(?:,?[ \n]{{1,2}}(?:(?!{PLACE})(?:[{U}\d][\w'’.\-/]*|of|the|floor|and|&|bin|al)))"
                  rf"{{1,16}}(?:,?[ \n]{{1,2}}{PLACE}){{0,3}}")
STREET = re.compile(rf"(?<!\w)(?:\d{{1,4}}[A-Za-z]?(?:[-–/]\d{{1,4}})?,?[ ])(?:[{U}][\w'’.-]*[ ]){{1,4}}(?:Street|St\.?|Road|Rd\.?|Avenue|Ave\.?|Lane|Ln\.?|Drive|Square|Sq\.?|Place|Court|Way|Close|Gardens|Quay|Embankment|Boulevard|Blvd\.?)(?!\w)(?:,?[ \n][{U}\d][\w'’.-]*){{0,7}}"
                    rf"|(?<!\w)[{U}][\w'’-]*(?:gatan|vägen|gaten|veien|kade|straat|laan|gade|vej|katu|tie|gränd|torget|straße|strasse|str\.|platz|allee|weg|plan|[ ]Straße|[ ]Strasse|[ ]Allee|[ ]Weg|[ ]Platz|damm|ufer|ring)[ ]\d{{1,4}}[a-zA-Z]?(?:[-–]\d+)?(?:,?[ \n](?:\d{{3}}[ ]?\d{{2}}|\d{{4,5}}|[{U}][\w-]+)){{0,4}}"
                    rf"|(?<!\w)(?:[{U}][\w'’-]*[ ]){{1,3}}(?:mnt|tn|pst|tee|väljak|tänav|maantee|puiestee)\.?[ ]\d{{1,4}}[a-zA-Z]?(?:[-–/]\d+)*(?:,?[ \n](?:\d{{5}}|[{U}][\w-]+)){{0,4}}"
                    rf"|(?<!\w)(?:Via|Viale|Corso|Piazza|Strada|Largo|Rue|Avenue|Boulevard|Place|Calle)[ ](?:(?:de|du|des|la|le|dei|della|del|di|al|n\.)[ ]|[{U}][\w'’-]*[ ,]{{1,2}}){{1,6}}(?:n\.[ ])?\d{{1,4}}(?:,?[ \n](?:\d{{5}}|[{U}][\w-]+)){{0,4}}"
                    rf"|(?<!\w)\d{{1,4}},?[ ](?:rue|avenue|boulevard|place|quai)[ ](?:(?:de|du|des|la|le|l['’])[ ]?){{0,2}}(?:[{U}][\w'’-]*[ ,]{{0,2}}){{1,4}}(?:\d{{5}}[ ][{U}][\w-]+)?")
ARAB = re.compile(r"(?:[\d+][\d\-–/.,+ ]*)?[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff](?:[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff\u200c-\u200f\u202a-\u202e\u2066-\u2069\d.,:;()«»\"'“”/%_\-–]|\s(?!\n))*")
WORD = re.compile(rf"{W}(?:{W}|['’‘](?={W}))*")


def fold(s):
    """Õ -> o, Å -> a: длина строки не меняется."""
    out = []
    for ch in s:
        b = unicodedata.normalize("NFD", ch)[0].lower() if ch not in "ЙйЁё" else {"Й": "й", "й": "й"}.get(ch, "е")
        out.append({"ø": "o", "đ": "d", "ł": "l", "ı": "i", "æ": "a", "ß": "s", "ð": "d"}.get(b, b)[:1] or ch)
    return "".join(out)


LEGAL = set("""addendum addenda annex annexes annexure recital recitals whereas hereto hereof herein hereby hereunder thereof therein thereto thereunder hereinafter aforementioned aforesaid notwithstanding severability indemnity
indemnification indemnify assignor assignee assignment novation counterparts counterpart waiver warranties representations covenants covenant undertakings undertaking force majeure majeur arbitration arbitrator arbitral jurisdiction
governing confidentiality remuneration reimbursement invoicing payable receivable deliverable deliverables milestone milestones timesheet timesheets appendix exhibit schedule schedules clause clauses subclause sublicense sublicensee
sublicence subcontractor subcontractors subcontract licence licences licencing tenancy lessor lessee grantor grantee guarantor mortgagee pledgor pledgee escrow lien liens tort estoppel rescission termination repudiation liquidated
consignment consignee consignor bailee incoterms exw fob cif dap ddp cpt cfr invoice proforma remittance setoff arrears accrual accruals probation gratuity repatriation onboarding notarised notarized notarisation apostille attestation
attested legalised shareholding shareholdings shareholders shareholder dividends dividend preemption preemptive dilution vesting tranche tranches earnout goodwill amortisation depreciation vat aed usd eur gbp sek rub chf
exclusivity noncompete noncircumvention nonsolicitation infringement royalties royalty sublease demise premises fitout fit-out ejari dewa tecom mohre freezone authorised authorized signatory signatories undersigned witnesseth
expiry renewal renewals prorated workdays workday remediate sublicensing derogation bona fide mutatis mutandis inter alia pari passu pro rata gdpr dirhams dirham signed initials""".split())


@lru_cache(None)
def common():
    p = Path(__file__).parent / "data" / "en_common.txt.gz"
    return frozenset(gzip.open(p, "rt").read().split())


def usual(w):
    """Обычное слово, а не имя."""
    w = re.sub(r"['’‘]s?$", "", fold(w))
    if w in LEGAL or re.search("[а-я]", w) and ROLE_STEM.fullmatch(w):
        return True
    if re.search("[а-я]", w):
        from .morph import info
        k = info(w)
        return bool(k["known"] and k["common"] and not k["name"])
    return w in common()


def _tidy(text, a, b):
    """Срезаем слева слова «The», «between», «Company», оставшиеся перед названием."""
    while True:
        m = re.match(rf"[\s«\"“”„(]*({W}+)[.:]?[\s]+", text[a:b])
        if not m or fold(m[1]) not in LEFT or m.end() >= b - a:
            return a
        a += m.end()


def firms(text):
    """-> [(начало, конец)] полных названий и [(начало, конец)] имён без правовой формы."""
    full, cores = [], []
    for rx in (FIRM, FIRM_PRE):
        for m in rx.finditer(text):
            a, b = _tidy(text, m.start("core"), m.end("core")), m.end("core")
            core = text[a:b].strip(" «»\"“”„,")
            f = m["form"]
            if not re.search(W, core) or fold(core) in LEFT or fold(core) in ROLES:
                continue
            if STATE.search(core) and not re.search(r"(?i)\btrading|consult", core):
                continue
            if f.upper() in ("AS", "SE", "AG", "OU") and (f not in ("AS", "SE", "AG", "OU") or core.isupper() and len(core.split()) > 2) and rx is FIRM:
                continue   # «THE SAME AS» капсом
            if rx is FIRM_PRE and f == "AS" and (text[max(0, m.start() - 30):m.start()].rstrip()[-1:].isupper() or usual(core.split()[0]) and core.isupper()):
                continue
            s = a if rx is FIRM else m.start()
            full.append((s, max(b, m.end())))
            cores.append((a, b))
    for m in BIZ.finditer(text):
        a = _tidy(text, m.start("core"), m.end("core"))
        ws = WORD.findall(text[a:m.end()])
        if len(ws) > 1 and (not all(usual(w) for w in ws) or "&" in text[a:m.end()]) and not all(fold(w) in ROLES | LEFT or usual(w) for w in ws[:-1]) and not STATE.search(text[a:m.end()]):
            full.append((a, m.end()))
            cores.append((a, m.end()))
    for m in [*FIRM_RU.finditer(text), *FIRM_NEST.finditer(text), *FIRM_LATQ.finditer(text)]:
        if not STATE.search(m["core"]):
            full.append((m.start(), m.end()))
            cores.append((m.start("core"), m.end("core")))
    for m in [*FIRM_RU2.finditer(text), *FIRM_OCR.finditer(text)]:
        if not STATE.search(m["core"]):
            full.append((m.start(), m.end()))
            cores.append((m.start("core"), m.end("core")))
    return full, cores


def aliases(text, full, cores):
    """Как ещё документ называет эти компании: (далее «Норд»), первое слово, аббревиатура."""
    out = {}
    put = lambda s, sure=True: out.setdefault(s if s[0] == "=" else " ".join(fold(s).split()), sure) if len(s.strip()) > 1 else None
    for a, b in cores:
        c = re.sub(r"[«»\"“”„]", "", text[a:b]).strip(" ,.-–&")
        c = re.sub(rf"(?:,?\s+(?:{FORMS}))+$", "", c).strip(" ,.-–&")
        ws = [w for w in WORD.findall(c)]
        if not ws or fold(c) in ROLES or fold(c) in LEFT:
            continue
        put(c)
        # первое слово само по себе узнаваемо, если это не обычное слово
        if len(ws) > 1 and len(ws[0]) > 3 and not usual(ws[0]) and fold(ws[0]) not in GEO:
            put(ws[0])
        if len(ws) > 2 and " ".join(ws[:2]) in c and not all(usual(w) for w in ws[:2]):
            put(" ".join(ws[:2]))
        if len(ws) > 1:
            put("=" + "".join(w[0] for w in ws).upper())
            put("=" + ".".join(w[0] for w in ws).upper())
    for a, b in full:   # (the “Agent” or “BH”), (далее «Норд»), hereinafter BH
        m = re.compile(r"[^()\n]{0,160}?\(([^()]{2,160})\)").match(text, b)
        zone = m[1] if m else text[b:b + 60] if re.match(r"\W{0,3}(?:hereinafter|далее|edaspidi|nedan)", text[b:b + 20], re.I) else ""
        for q in re.findall(r"[«\"“”„‘']([^»\"“”’'„\n]{2,40})[»\"“”’']", zone):
            qs, near = [fold(w) for w in WORD.findall(q)], {fold(w) for w in WORD.findall(text[a:b])}
            if qs and all(usual(w) or w in ROLES for w in qs) and not near & set(qs) and not (len(qs) == 1 and q.isupper() and len(q) < 6):
                continue   # («Seller»), («Products»): термин, а не название
            if not all(fold(w) in ROLES or fold(w) in LEFT for w in WORD.findall(q)) and re.search(rf"[{U}]", q):
                put(q if not q.isupper() or len(q) > 5 else "=" + q)
    # («Kite Hill») где угодно в тексте, если это начало или часть уже найденного названия
    whole = [f" {' '.join(fold(w) for w in WORD.findall(text[a:b]))} " for a, b in cores]
    for q in re.findall(r"(?=[«\"“”„]([^«»\"“”„\n]{3,40})[»\"“”])", text):
        qs = [fold(w) for w in WORD.findall(q)]
        if qs and not all(w in ROLES | LEFT or ROLE_STEM.fullmatch(w) for w in qs) and re.search(rf"[{U}]", q[:1]) and any(f" {' '.join(qs)} " in w for w in whole):
            put(q)
    return out


GEO = set("""dubai emirates emirate gulf arab arabian middle east west north south europe european nordic scandinavian baltic estonia estonian eesti sweden swedish svenska london paris berlin milan rome tallinn tartu
stockholm uppsala goteborg malmo hamburg munich moscow москва россия российск санкт петербург jumeirah deira marina sharjah asia asian africa african american america global international""".split())


def spread(text, table, typ, prio, low=()):
    """Все прочие упоминания найденных названий, в том числе с опечаткой распознавания."""
    out, f = [], fold(text)
    for s, sure in table.items():
        exact = s.startswith("=")
        toks = re.findall(r"\w+|&", s[1:] if exact else s)
        if not toks:
            continue
        rx = r"[\W_]{1,3}".join(re.escape(t) if len(t) < 4 or exact or not re.search("[а-я]", t) else re.escape(re.sub("[аеиоуыэюяйь]+$", "", t) if len(t) > 4 else t) + "[а-я]{0,3}" for t in toks)
        for m in re.finditer(rf"(?<![^\W_]){rx}(?![^\W_])", text if exact else f):
            v = text[m.start():m.end()]
            if not exact and not re.search(rf"[{U}\d]", v[:1]) and "@" not in text[max(0, m.start() - 1):m.end() + 1]:
                continue
            out.append(Span(m.start(), m.end(), typ, prio, sure))
    return out


def fuzzy(text, good, taken, prio=44):
    """Слова, которые отличаются от найденного имени или названия на одну-две буквы: так ошибается распознавание."""
    from rapidfuzz import process
    from rapidfuzz.distance import Levenshtein as L
    pool = {w: t for w, t in good.items() if len(w) > 4}
    if not pool:
        return []
    out, keys, seen = [], list(pool), {}
    for m in WORD.finditer(text):
        w = m[0]
        if len(w) < 5 or not w[0].isupper() or any(a <= m.start() < b for a, b in taken):
            continue
        k = fold(w)
        if k not in seen:
            r = process.extractOne(k, keys, scorer=L.distance, score_cutoff=1 if len(k) < 9 else 2)
            seen[k] = pool[r[0]] if r and (r[0][0] == k[0] or len(k) > 6) else None
            if seen[k] and usual(k):
                seen[k] = None
        if seen[k]:
            out.append(Span(m.start(), m.end(), seen[k], prio, False))
    return out


def iban_ok(s):
    s = re.sub(r"\W", "", s)
    if not 15 <= len(s) <= 34:
        return False
    return int("".join(str(int(c, 36)) for c in s[4:] + s[:4])) % 97 == 1


def find(text, hide_firms=True):
    """Находки слоя 4 на тексте с переносами строк."""
    out = []
    add = lambda a, b, t, p, sure=True: out.append(Span(a, b, t, p, sure)) if b > a else None
    flat = text.replace("\n\n", "\ue003\ue003").replace("\n", " ").replace("\ue003", "\n")   # перенос строки внутри абзаца не граница
    for m in IBAN.finditer(flat):
        ok = iban_ok(m[0])
        if ok or re.search(r"(?i)iban|account|konto|сч[её]т", flat[max(0, m.start() - 60):m.start()]) or m[0][:2] in ("AE", "EE", "SE", "GB", "DE", "FR", "IT", "CH", "NL"):
            add(m.start(), m.end(), "СЧЕТ", 97, ok)
    for m in EID.finditer(flat):
        add(m.start(), m.end(), "ПАСПОРТ", 97)
    for rx, t, p in ((PASS, "ПАСПОРТ", 91), (REG, "РЕГНОМЕР", 87), (ACC, "СЧЕТ", 86)):
        for m in rx.finditer(flat):
            v = m["v"]
            if re.fullmatch(r"(?:19|20)\d\d", v) or re.fullmatch(r"\d{1,2}[./-]\d{1,2}[./-]\d{2,4}", v.strip()) or len(digits(v)) < 4 and not re.search("[A-Z]", v):
                continue
            # «Licence No. 12345 issued …»: код не забирает следующее слово
            v = re.match(r"[A-Z\d./\-]*\d[A-Z\d./\-]*(?: (?=[A-Z]*\d)[A-Z\d./\-]+)*", v)
            e = m.start("v") + (v.end() if v else len(m["v"]))
            add(m.start("v"), e, t, p)
    for m in SE_ID.finditer(flat):
        near = re.search(r"(?i)org|reg|företag|bolag", flat[max(0, m.start() - 40):m.start()])
        add(m.start(), m.end(), "РЕГНОМЕР" if near else "ПАСПОРТ", 83, bool(near))
    for m in EE_ID.finditer(flat):
        add(m.start(), m.end(), "ПАСПОРТ", 83, False)
    for rx in (BORN, BORN2):
        for m in rx.finditer(flat):
            add(m.start("v"), m.end("v"), "ДАТА_РОЖД", 90)
    for m in PHONE.finditer(flat):
        if 8 <= len(digits(m[0])) <= 15:
            add(m.start(), m.end(), "ТЕЛЕФОН", 86)
    for m in PHONE_L.finditer(flat):
        if len(digits(m["v"])) > 6:
            add(m.start("v"), m.end("v"), "ТЕЛЕФОН", 85)
    for rx, p in ((POBOX, 72), (ADDR, 71), (STREET, 70)):
        for m in rx.finditer(flat):
            add(m.start(), m.end(), "АДРЕС", p)
    if hide_firms:
        for m in SITE.finditer(flat):
            add(m.start(), m.end(), "АККАУНТ", 74)
        full, cores = firms(flat)
        for a, b in full:
            add(a, b, "КОМПАНИЯ", 76)
        for m in LABEL_FIRM.finditer(flat):
            v = m["v"].rstrip()
            v = re.split(r"\s{2,}|,\s(?=[a-zа-я])", v)[0]
            if not re.search(r"\d{5}|@", v) and fold(v) not in ROLES and not STATE.search(v) and not all(usual(w) and fold(w) in (ROLES | LEFT) for w in WORD.findall(v)):
                add(m.start("v"), m.start("v") + len(v), "КОМПАНИЯ", 53, False)
                if len(WORD.findall(v)) > 1:
                    cores.append((m.start("v"), m.start("v") + len(v)))
        out += spread(flat, aliases(flat, full, cores), "КОМПАНИЯ", 73)
    for rx, p, sure in ((MR, 58, True), (BY, 57, False), (LABEL_MAN, 56, False)):
        for m in rx.finditer(flat):
            a, b = m.start("v"), m.end("v")
            ws = WORD.findall(m["v"])
            if not ws or any(fold(w) in ROLES for w in ws[:1]) or all(fold(w) in ROLES or fold(w) in LEFT for w in ws):
                continue
            while ws and (fold(ws[-1]) in ROLES or fold(ws[-1]) in LEFT) and len(ws) > 1:   # «Anna Berg Director»
                b = a + text[a:b].rfind(ws[-1])
                ws.pop()
            if rx is not MR and all(usual(w) for w in ws) and len(ws) < 2:
                continue
            add(a, b, "ФИО", p, sure)
    # ячейка или строка целиком из двух-трёх незнакомых слов с большой буквы: «Andres Põder»
    for m in re.finditer(rf"(?m)^[ \t]*((?:[{U}](?:{W}|['’\-](?={W}))+)(?:[ ](?:{PART}[ ])?[{U}](?:{W}|['’\-](?={W}))+){{1,3}})[ \t]*$", text):
        ws = [fold(w) for w in WORD.findall(m[1])]
        if not re.search("[А-Яа-я]", m[1]) and not any(w in ROLES | LEFT | GEO for w in ws) and sum(usual(w) for w in ws) < len(ws) - (len(ws) > 2):
            add(m.start(1), m.end(1), "ФИО", 44, False)
    if pii.ready():
        hits = pii.find(flat)
        for x, y, t, q in pii.find(flat, 0.12):   # неуверенное берём, только если внутри и правда похоже на имя
            if t == "ФИО" and y - x < 90:
                for m in re.finditer(rf"(?<!\w){NAMEW}(?:{S1}(?:{PART}{S1})?{NAMEW}){{0,4}}", flat[max(0, x):y]):
                    ws = WORD.findall(m[0])
                    if len(m[0]) > 2 and not all(usual(w) or fold(w) in ROLES | LEFT | GEO for w in ws):
                        hits.append((x + m.start(), x + m.end(), t, q))
        for a, b, t, q in hits:
            if t == "ФИО" and (m := re.compile(rf"[ ]({NAMEW})(?!\w)").match(flat, b)) and b - a < 40 and not usual(m[1]) and len(WORD.findall(flat[a:b])) < 3 and flat[a].isupper():
                b = m.end()   # «Märt» без «Saar»
            v = flat[a:b]
            if t == "ДАТА":
                continue
            if t == "ФИО":
                m = re.match(rf"(?:{TITLE}\.?|г-н\w*|г-ж\w*|госпо\w+|гражданин\w*|гр\.)\s+", v)
                a += m.end() if m else 0
                v = flat[a:b]
                ws = WORD.findall(v)
                if not ws or all(fold(w) in ROLES or fold(w) in LEFT for w in ws) or not re.search(rf"[{U}]", v) and len(ws) < 2:
                    continue
                add(a, b, "ФИО", 57, q > 0.8)
            elif t == "НОМЕР":
                m = re.match(r"(?:[^\W\d_]{3,}[ .:№]+)+(?=.*\d)", v)
                a += m.end() if m else 0
                v = flat[a:b]
                if len(digits(v)) < 5 or re.fullmatch(r"[\d., ]+(?:AED|USD|EUR|руб\w*)?", v) and re.search(r"[.,]\d\d$", v):
                    continue
                left = flat[max(0, a - 50):a]
                if re.search(r"(?i)(?:contract|agreement|invoice|order|договор\w*|сч[её]т\w*|акт\w*|приложени\w+|заказ\w*|leping\w*|avtal\w*|faktura|ref\.?|reference|swift|bic|бик)\W*(?:no\.?|№|nr\.?|number|from|от)?\W*$", left):
                    continue
                k = "ПАСПОРТ" if PASS_NEAR.search(left) else "СЧЕТ" if ACC_NEAR.search(left) else "РЕГНОМЕР"
                add(a, b, k, 62, q > 0.8)
            elif t == "АДРЕС":
                if re.fullmatch(rf"(?:{PLACE}|[\s,.])+", v) or not re.search(r"\d", v) and len(v) < 25 and q < 0.9:
                    continue
                if not re.search(r"\d", v) and len(WORD.findall(v)) < 3:
                    continue
                add(a, b, "АДРЕС", 63, q > 0.8)
            elif t == "ТЕЛЕФОН" and len(digits(v)) < 6 or t == "АККАУНТ" and not hide_firms and "@" not in v:
                continue
            else:
                add(a, b, t, 64, q > 0.8)
    for m in ARAB.finditer(text):   # арабский текст проверить некому, поэтому прячем целиком
        if len(re.findall(r"[\u0600-\u06ff]", m[0])) > 2:
            add(m.start(), m.end(), "АРАБСКИЙ", 99, True)
    return out


PASS_NEAR = re.compile(r"(?i)passport|паспорт|passi|\bid\b|identity|isikukood|personnummer|emirates|удостов|visa")
ACC_NEAR = re.compile(r"(?i)account|a/c|iban|konto|сч[её]т|р/с|к/с|bankgiro")


def people(text, spans):
    """Фамилии и имена найденных людей ищем по всему документу: в подписях, списках и сносках."""
    toks, low = {}, {fold(m[0]) for m in WORD.finditer(text) if m[0].islower()}
    for s in spans:
        if s.type != "ФИО" or not (s.sure or s.prio >= 56):
            continue
        v = text[s.start:s.stop]
        ws = [w for w in WORD.findall(v) if len(w) > 2 and w[0].isupper() and fold(w) not in PARTS]
        for w in ws:
            k = fold(w)
            if k in ROLES or k in LEFT or k in MONTHS:
                continue
            toks[k] = toks.get(k, False) or not usual(w)
    out = []
    taken = [(s.start, s.stop) for s in spans]
    for m in WORD.finditer(text):
        k = fold(m[0])
        if k not in toks or not m[0][0].isupper():
            continue
        if toks[k]:
            out.append(Span(m.start(), m.end(), "ФИО", 45, True))
            continue
        # фамилия равна обычному слову (Stone, Hill, Will): нужна большая буква не в начале предложения
        left = text[max(0, m.start() - 4):m.start()]
        first = not left.strip() or re.search(r"[.!?:;|\n•\d)][ \n]*$", left)
        nxt = re.match(r"[ \n]([^\W\d_]+)", text[m.end():m.end() + 25])
        prv = re.search(r"([^\W\d_]+)\.?[ \n]$", text[max(0, m.start() - 25):m.start()])
        pair = nxt and nxt[1][0].isupper() and fold(nxt[1]) in toks or prv and prv[1][0].isupper() and fold(prv[1]) in toks
        if pair:
            out.append(Span(m.start(), m.end(), "ФИО", 45, True))
            continue
        if first or k in low and k in ("will", "may", "mark", "grant", "bill", "art", "van", "rose", "hope", "faith", "sue", "drew"):
            continue
        if nxt and nxt[1][0].isupper() and fold(nxt[1]) not in toks and usual(nxt[1]):   # Stone Works, Hill Street
            continue
        out.append(Span(m.start(), m.end(), "ФИО", 41, False))
    return out, {k for k, v in toks.items() if v}


PARTS = set("bin bint ibn al el de del della di da dos van von der den le la af zu ter mr mrs ms dr prof sheikh eng".split())
MONTHS = set("january february march april may june july august september october november december".split())


ACRO = set("UAE EU UK US USA IT HR NO ID PO VAT AE EE SE DE FR RU AS AB OF OR IN ON AT BY IS IF AN CV CEO CFO COO CTO PM AM TRN LLC LTD FZE INC NDA KYC SLA SOW KPI IP PC TV API PDF РФ ОАЭ ООО АО ПАО ИП НДС ИНН КПП РД ТЗ ДС СП".split())


def listed(text, spans):
    """Перечень через запятую: между двумя найденными людьми стоит третий, «…, Victoria Ten, …»."""
    ps = sorted((s for s in spans if s.type == "ФИО"), key=lambda s: s.start)
    out = []
    for a, b in zip(ps, ps[1:]):
        m = re.fullmatch(rf"[ ]?[,;]\s{{1,2}}((?:{NAMEW}[ ]?){{1,4}}(?:[,;]\s{{1,2}}(?:{NAMEW}[ ]?){{1,4}}){{0,3}})[,;]?\s{{1,2}}(?:and |и |och |ja )?", text[a.stop:b.start])
        if m:
            for x in re.finditer(r"[^,;]+", m[1]):
                v = x[0].strip()
                if not any(fold(w) in ROLES or fold(w) in LEFT for w in WORD.findall(v)):
                    i = a.stop + m.start(1) + x.start() + x[0].index(v)
                    out.append(Span(i, i + len(v), "ФИО", 48, False))
    return out


def initials(text, bounds, spans):
    """«J.K.» в углу страницы или «Initials: JK», если такие инициалы есть у кого-то из найденных людей."""
    known = set()
    for s in spans:
        if s.type == "ФИО":
            ws = [w for w in WORD.findall(text[s.start:s.stop]) if w[0].isupper()]
            if 2 <= len(ws) <= 5:
                known |= {fold(ws[0][0] + ws[-1][0]), fold("".join(w[0] for w in ws)), fold(ws[-1][0] + ws[0][0])}
    out = []
    for m in re.finditer(rf"(?<![^\W_])[{U}]\.?[ ]?-?[{U}]\.?(?:[ ]?[{U}]\.?)?(?![^\W_])", text):
        k = fold(re.sub(r"\W", "", m[0]))
        if k not in known:
            continue
        if m[0] in ACRO:
            continue
        out.append(Span(m.start(), m.end(), "ФИО", 43, False))
    return out


ADDR_AT = re.compile(r"(?i)(?:registered (?:office|address)|principal place of business|office address|legal address|postal address|business address|premises|venue|address(?:es)?|residing|resident|residence|domiciled|located|situated|having its (?:registered )?office|offices?|of|aadress\w*|asukoht|asukohaga|elukoht|adress|säte|юридический адрес|фактический адрес|почтовый адрес|адрес\w*|место нахождения|проживающ\w+|зарегистрирован\w*|расположенн\w+)(?: (?:is|is at|at|in|of|on|и|по|адресу|по адресу|for notices|жительства|регистрации))*[ ]*[:|,\n]?[ \n|]*$")
LOWOK = set("им korrus lgh etg og stock piso piano étage пр т ш наб б р th nd rd am tr bldg lit litera лит литера участок зона свободная свободной зоны порт порта а я здание корпуса промзона территория of al el the and de la du des di del della bin küla vald maakond linn mk tn mnt pst km no floor building st ул д кв г обл р-н пом оф к стр корп помещ офис область край район город улица дом квартира помещение корпус строение этаж комната шоссе проспект переулок набережная".split())


def _chunk_ok(c):
    ws = re.findall(r"[^\W\d_]+", c)
    bad = [w for w in ws if w[0].islower() and fold(w) not in LOWOK]
    return 0 < len(c.strip()) < 48 and len(ws) < 7 and not bad and not re.search(r"[:;()\[\]«»\"“”|]", c) and not any(fold(w) in ROLES or fold(w) in ("represented", "hereinafter", "tel", "phone", "email", "e", "mail", "fax", "trn", "инн", "огрн", "кпп", "тел", "iban") for w in ws)


PLACEW = re.compile(r"(?i)\b(?:tower|building|square|island|street|road|city|park|zone|plaza|house|centre|center|floor|villa|marina|residence|quay|walk|court|gebäude|küla|vald|maakond|улица|проспект|переулок|бизнес-центр)\b|\bAl [A-Z]")
CHUNK = re.compile(r"[ \n]{0,2}([^,\n|;()]{1,48}?(?:\n[^,\n|;()]{1,30}?)?)(?=,|\n\n|\n|\||;|(?<!\W\w)(?<!\W\w\w)(?<!\W\w\w\w)(?<!корп)(?<!bldg)\.(?:\s|$)|[ ]?\(|\)|$)")
SAID = re.compile(r"(?i)\b(?:registered (?:office|address)|principal place of business|(?:office|legal|postal|business|correspondence|delivery|home|residential|factory|site|service|notice|billing|registered) address|(?:having|with|has|whose) (?:its |an |his |her |their )?(?:registered |principal |head |main )?offices?|residing|resident|domiciled|(?:located|situated)|address(?:ed|es)?|venue|premises|aadress\w*|asukoht|asukohaga|elukoht|adress|säte|юридический адрес|фактический адрес|почтовый адрес|адрес\w*|(?:delivery|installation|project) site|место (?:нахождения|жительства|монтажа|поставки|проведения|доставки|разгрузки|погрузки|оказания услуг)|проживающ\w+|зарегистрированн\w+|расположенн\w+)(?:[ ](?:is|are|at|in|of|on|и|по|for notices|to|адресу|the|жительства|регистрации|goods receiving unit|company|landlord|tenant)){0,4}[ ]*[:|\n]?[ |\n]*(?=\w)")
CODEP = re.compile(r"(?<![\w-])(?:(?:[A-Z]{1,2}-)?\d{4,6}[ ][A-ZÀ-Þ][\w'’-]+|\d{3}[ ]\d{2}[ ][A-ZÅÄÖ][\w-]+|[A-Z][a-z]+(?:[ ][A-Z][a-z]+)?[ ][A-Z]{1,2}\d[A-Z\d]?[ ]\d[A-Z]{2}|[A-Z]{1,2}\d[A-Z\d]?[ ]\d[A-Z]{2})(?!\w)")


def said(text, stops):
    """Адрес сразу после «with its registered office at» и вокруг почтового индекса: части через запятую, хотя бы одна с цифрой."""
    out, hard = [], [(s.start, s.stop) for s in stops if s.type not in ("ФИО", "РЕГНОМЕР") and s.prio > 73]
    free = lambda a, b: not any(x < b and a < y for x, y in hard)
    for m, begin in [(m, m.end()) for m in SAID.finditer(text)] + [(m, m.start()) for m in START.finditer(text)]:
        i, last, n = begin, None, 0
        while c := CHUNK.match(text, i):
            if not _chunk_ok(c[1]) or not free(c.start(1), c.end(1)) or not re.match(rf"[{U}\d«\"]", c[1].strip()) and fold(re.match(r"\w*", c[1].strip())[0]) not in LOWOK or fold(c[1].split()[0]) in ("the", "this", "each", "if", "any", "in"):
                break
            last, n = c.end(1), n + 1
            if text[last:last + 1] != ",":
                break
            i = last + 1
        if last and re.search(r"\d", text[begin:last]) and (n > 1 or last - begin > 14 and begin == m.end()):
            out.append(Span(begin, last, "АДРЕС", 72, True))
    for m in CODEP.finditer(text):
        a, n = m.start(), 0
        while n < 4 and (p := re.search(r"(?:^|(?<=[,|\n;:(]))[ ]?([^,|\n;:()]{2,45}),[ \n]{0,2}$", text[max(0, a - 50):a])) and _chunk_ok(p[1]) and free(a - 50 + p.start(1) if a > 50 else p.start(1), a):
            a, n = max(0, a - 50) + p.start(1), n + 1
        # первая часть стоит посреди фразы: «Unit at Am Klopferspitz 19a, …»
        if p := re.search(rf"(?:\b(?:at|to|in|on|of|by|bei|på|aadressil)[ \n])((?:[{U}\d][\w'’.-]*[ ]?){{1,5}}),[ \n]{{0,2}}$", text[max(0, a - 60):a]):
            a, n = max(0, a - 60) + p.start(1), n + 1
        if n and re.search(r"\d", text[a:m.start()]):
            out.append(Span(a, m.end(), "АДРЕС", 72, True))
    return out


def grow(text, spans, stops):
    """Адрес разорван на куски: добираем соседние части через запятую и начало после «registered office at»."""
    busy = sorted((s.start, s.stop) for s in stops if not (s.type == "ФИО" and PLACEW.search(text[max(0, s.start - 1):s.stop + 9])))
    free = lambda a, b: not any(x < b and a < y for x, y in busy)
    for s in spans:
        if s.type != "АДРЕС" or not re.search(r"\d", text[s.start:s.stop]) and s.stop - s.start < 12:
            continue
        while m := re.compile(r"(,[ \n]{0,2}|[ \n]|[ ]?[-–][ ]?)([^,\n|;:()]{1,48}?)(?=,|\n|\||;|\.(?:\s|$)|\(|\)|$)").match(text, s.stop):
            c = m[2]
            if not _chunk_ok(c) or not free(m.start(2), m.end(2)) or m[1].strip() == "" and not re.match(rf"[{U}\d]", c) or re.match(r"(?:The|This|Each|In|If|Any)\b", c) \
                    or "\n" in m[1] and "," not in m[1] and not re.search(r"\d", c):
                break
            s.stop = m.end(2)
        if m := re.compile(r"[ .,\n]{0,3}№?\d{1,5}[а-яА-Яa-zA-Z]?(?!\w)").match(text, s.stop) if re.search(r"(?:пом|помещ|кв|оф|офис|д|корп|стр|unit|office|flat|room|box)\.?$", text[s.start:s.stop], re.I) else None:
            s.stop = m.end()
        # влево: до слова-подсказки или до начала ячейки
        lo = max(text.rfind("\n\n", 0, s.start) + 2, s.start - 110, 0)
        left = text[lo:s.start]
        for m in re.finditer(rf"(?=[{U}\d«\"])", left):
            a = lo + m.start()
            if a and text[a - 1].isalnum() or not (ADDR_AT.search(left[:m.start()]) or m.start() == 0 and lo and text[lo - 2:lo] == "\n\n"):
                continue
            seg = text[a:s.start]
            parts = [p for p in re.split(r",\s*", seg) if p.strip()]
            if parts and all(_chunk_ok(p) for p in parts) and free(a, s.start):
                s.start = a
                break
    return spans


LONG = re.compile(r"(?<![\w.,/-])(?:[A-ZА-Я]{1,5}[- ]?)?\d(?:[ \-/]?\d){5,}[A-Z]?(?![\d]|[.,]\d)")
KEEP_NUM = re.compile(r"(?i)(?:contract|agreement|invoice|order|purchase|p\.?o\.?|договор\w*|соглашен\w*|сч[её]т-?фактур\w*|сч[её]т\w*|акт\w*|приложени\w*|заказ\w*|заявк\w*|поручени\w*|leping\w*|avtal\w*|faktura|ref(?:erence)?|addendum|swift|bic|бик|aed|usd|eur|gbp|sek|\$|€|£|₽|sum of|amount|total)[ .:|]*(?:no\.?|№|nr\.?|number|numbers?|ref|from|от|of)?[ .:|#]*$")


def numbers(text):
    """Длинные номера без подписи: лишняя метка дешевле пропущенного паспорта. Суммы, даты и номера договоров не трогаем."""
    out = []
    for m in LONG.finditer(text):
        d, after = digits(m[0]), text[m.end():m.end() + 14]
        if len(d) < 6 or KEEP_NUM.search(text[max(0, m.start() - 28):m.start()]) or re.match(r"[ \n]?(?:AED|USD|EUR|GBP|SEK|руб|₽|\$|€|дирхам|dirham|euro|%)", after, re.I):
            continue
        if re.fullmatch(r"\d{1,3}(?: \d{3})+", m[0]) or re.fullmatch(r"\d{1,4}[-/]\d{1,2}[-/]\d{1,4}", m[0]) or re.fullmatch(r"\d+0000", m[0]) or re.fullmatch(r"(?:19|20)\d\d[-–/](?:19|20)\d\d", m[0]):
            continue
        out.append(Span(m.start(), m.end(), "РЕГНОМЕР", 30, False))
    return out


def unknown(text, spans):
    """Строгий режим: слово с большой буквы, которого нет среди обычных слов, прячем, даже если непонятно, что это."""
    from .morph import info
    busy, low = [(s.start, s.stop) for s in spans], {fold(m[0]) for m in WORD.finditer(text) if m[0].islower()}
    free = lambda a, b: not any(x < b and a < y for x, y in busy)
    out = []
    for m in WORD.finditer(text):
        w, k = m[0], fold(m[0])
        if len(w) < 3 or not w[0].isupper() or not free(m.start(), m.end()) or k in low or k in GEO | ROLES | LEFT | MONTHS or w in ACRO or w.isupper() and len(w) < 6:
            continue
        if re.search("[а-я]", k):
            i = info(w)
            if i["known"] and not (i["name"] or i["patr"] or i["surn"]) or i["common"] and not i["name"]:
                continue
        elif usual(w) and not re.search("[à-žÀ-Ž]", w) or k.rstrip("s") in common():
            continue
        out.append(Span(m.start(), m.end(), "СЛОВАРЬ", 20, False))
    # два обычных слова с большой буквы посреди предложения: «Blue Horizon», «Grace Hill»
    return out


ROLE_STEM = re.compile(r"(?:принципал|агент|исполнител|заказчик|займодав|заимодав|заемщик|продав[ец]|покупател|поставщик|подрядчик|арендодател|арендатор|доверител|поверенн|комитент|комиссионер|инвестор|учредител|участник|акционер|лицензиа|экспедитор|перевозчик|"
                       r"грузополучател|грузоотправител|хранител|поклажедател|цедент|цессионар|гарант|бенефициар|страхов|правообладател|субагент|субподрядчик|сторон|договор|соглашен|услуг|товар|работодател|работник|плательщик|получател|директор|бухгалтер|"
                       r"председател|секретар|представител|приложени|протокол|общество|обществ|компани|филиал|заявк|поручени|территори|монтажник|товарн|дивиденд|"
                       r"taitja|tellija|teenus|teenuste|toode|toodet|tooandja|tootaja|uurnik|uurileandja|muuja|ostja|leping|osapool|konsult|kunde|uppdrag|leverantor|bolag|avtal|bestallare|arbetsgivar|arbetstagar|hyresgast|hyresvard|parterna|"
                       r"leaver|warrantor|covenantor|guarantor|indemni|assignor|assignee|transferor|transferee|subsidiar|president|officer|executive|receiver|carrier|charterer|consignee|consignor|shipper|forwarder|depositor|arbitrator|witness|notary|advis|counterpart|signator|geschaftsfuhrer)[a-zа-я]{0,5}")
LABELS = set("iban инн огрн огрнип кпп trn vat tin ogrn inn kpp tel тел bic бик swift снилс passport паспорт name date phone telephone email mail fax номер number no nr reg sort code nationality".split())


def terms(text):
    """Слова, которые договор сам объявил своими терминами: (the “Seller”), (далее — «Товар»)."""
    out = set()
    for m in re.finditer(r"[(,][^()«»\"“”„]{0,60}[«\"“”„]([^»\"“”„\n]{3,40})[»\"“”]\s*\)", text):
        ws = WORD.findall(m[1])
        if ws and all(usual(w) or fold(w) in ROLES or ROLE_STEM.fullmatch(fold(w)) for w in ws):
            out.add(" ".join(map(fold, ws)))
    return out


def tidy(text, spans, defined):
    """Роли и подписи полей («Принципал», «Konsulten», «IBAN») не данные: снимаем их целиком и с краёв находки."""
    role = lambda w: fold(w) in ROLES or fold(w) in LABELS or bool(ROLE_STEM.fullmatch(fold(w)))
    out = []
    for s in spans:
        if s.prio >= 98 or s.type in ("АДРЕС", "EMAIL", "ТЕЛЕФОН", "АККАУНТ", "АРАБСКИЙ"):
            out.append(s)
            continue
        ws = list(re.finditer(r"[\w'’-]+", text[s.start:s.stop]))
        if s.type in ("ФИО", "КОМПАНИЯ", "СЛОВАРЬ") and (ws and all(role(w[0]) for w in ws) or s.type != "КОМПАНИЯ" and " ".join(fold(w[0]) for w in ws) in defined):
            continue
        a, b = s.start, s.stop
        if s.type != "КОМПАНИЯ":
            while len(ws) > 1 and role(ws[0][0]) and not re.search(r"\d", ws[0][0]):
                ws.pop(0)
                a = s.start + ws[0].start()
            while s.type == "ФИО" and len(ws) > 1 and role(ws[-1][0]):
                ws.pop()
                b = s.start + ws[-1].end()
        elif not any(re.search(r"\w", w[0]) for w in ws):
            continue
        if ws and len(ws) == 1 and role(ws[0][0]):
            continue
        out.append(Span(a, b, s.type, s.prio, s.sure))
    return out


def cover(text, spans):
    """Пересечения без потерь: важная находка берётся целиком, от остальных остаются непокрытые хвосты."""
    rest, ppl = [s for s in spans if s.type != "ФИО"], []
    for s in sorted((s for s in spans if s.type == "ФИО"), key=lambda s: (s.start, -s.stop)):   # перекрывшиеся куски одного имени берём вместе
        p = ppl[-1] if ppl else None
        if p and s.start < p.stop and max(p.stop, s.stop) - p.start < 70:
            ppl[-1] = Span(p.start, max(p.stop, s.stop), "ФИО", max(p.prio, s.prio), p.sure or s.sure)
        else:
            ppl.append(Span(s.start, s.stop, s.type, s.prio, s.sure))
    spans, done = rest + ppl, []
    for s in sorted(spans, key=lambda s: (-s.prio, -(s.stop - s.start), s.start)):
        left = [(s.start, s.stop)]
        for d in done:
            left = [p for a, b in left for p in ((a, min(b, d.start)), (max(a, d.stop), b)) if p[0] < p[1]] if any(a < d.stop and d.start < b for a, b in left) else left
        for a, b in left:
            v = text[a:b]
            if (a, b) != (s.start, s.stop):
                while (m := re.match(r"[\W_]*([^\W\d_]+)[\s.,]+(?=\w)", text[a:b])) and fold(m[1]) in LEFT:
                    a += m.end()
                v = text[a:b]
            l, r = len(v) - len(v.lstrip(" ,.;:|()\n\t«»\"“”-–")), len(v.rstrip(" ,;:|\n\t«\"“-–"))
            if r <= l:
                continue
            whole = (a, b) == (s.start, s.stop)
            v = v[l:r]
            if not whole and (not re.search(r"\w{2}", v) or s.type == "ФИО" and not re.search(rf"[{U}]", v) or all(fold(w) in LEFT | ROLES | PARTS for w in re.findall(r"\w+", v))):
                continue
            done.append(Span(a + l, a + r, s.type, s.prio, s.sure) if not whole else s)
    return sorted(done, key=lambda s: s.start)
