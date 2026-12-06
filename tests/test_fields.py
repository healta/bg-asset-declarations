"""Every field reader in scripts/fields.py, with values as people type them in the register.

Each case is (field type, value, expected status, expected value or None to skip the value check).
When the corpus test reports an unknown value, the rule that handles it gets a case here.
Names of people in these cases are made up.
"""

import unittest
from xml.etree import ElementTree as ET

from tests import ROOT  # noqa: F401
import fields as F
from fields import EMPTY, INVALID, NONE, OK, UNKNOWN

ANY = object()

CASES = [
    # ---- amounts and prices
    ("amount", "12 500,50", OK, 12500.5),
    ("amount", "няма", NONE, None),
    ("amount", "-", NONE, None),
    ("amount", "(", NONE, None),
    ("amount", "###", INVALID, "spreadsheet artefact"),
    ("amount", "лв", INVALID, "currency or a letter instead of an amount"),
    ("amount", "BGN", INVALID, "currency or a letter instead of an amount"),
    ("amount", "Уникредит", INVALID, "text instead of an amount"),
    ("amount", "разплащателна сметка", INVALID, "text instead of an amount"),
    ("price", "85000", OK, 85000),
    ("price", "наследство", NONE, None),
    ("price", "Наслесство", NONE, None),
    ("price", "дарение", NONE, None),
    ("price", "обща цена", NONE, None),
    ("price", "цената е платена с апартамента град Плевен", NONE, None),
    ("price", "закупен от бащата", NONE, None),
    ("price", "по стопански начин", NONE, None),
    ("price", "вкл. в цената на апартамента", NONE, None),
    ("income", "24 000", OK, 24000),
    ("income", "пенсионер", NONE, None),
    ("income", "не съм запозната", NONE, None),
    ("income", "НП", NONE, None),
    ("income", "п", INVALID, "stray letters"),
    # ---- currency
    ("currency", "лв.", OK, "BGN"),
    ("currency", "ФЖХ", OK, "BGN"),
    ("currency", "21338", INVALID, "a number in the currency column"),
    ("currency", "едно", INVALID, "a number in the currency column"),
    # ---- years, numbers, sequence numbers
    ("year", "2015", OK, 2015),
    ("year", "2015 г.", OK, 2015),
    ("year", "0", NONE, None),
    ("year", "наследство", NONE, None),
    ("year", "2925", INVALID, "not a valid year"),
    ("year", "2029", INVALID, "year in the future"),
    ("year", "25", INVALID, "not a valid year"),
    ("year", "2500", INVALID, "not a valid year"),
    ("year", "пред. Договор", INVALID, "text instead of a year"),
    ("area", "85,5", OK, 85.5),
    ("area", "н.п.", NONE, None),
    ("area", "празно", NONE, None),
    ("area", "кв.м", NONE, None),
    ("area", "неясно от нотариалния акт", NONE, None),
    ("area", "к", INVALID, "not a number"),
    ("number", "100", OK, 100),
    ("number", "сто", OK, 100),
    ("number", "няма данни", NONE, None),
    ("seq", "1", OK, None),
    ("seq", "1.", OK, None),
    ("seq", "2а", OK, None),
    ("seq", "#N/A", INVALID, "spreadsheet artefact"),
    ("seq", '=ROW()-@ROW(Table9)&"."', INVALID, "spreadsheet artefact"),
    # ---- shares of ownership
    ("share", "1/2", OK, 0.5),
    ("share", "1\\2", OK, 0.5),
    ("share", "!/2", OK, 0.5),
    ("share", "1/!", OK, 1.0),
    ("share", "1|1", OK, 1.0),
    ("share", "1/_1", OK, 1.0),
    ("share", "1-2", OK, 0.5),
    ("share", "¼", OK, 0.25),
    ("share", "0/25", OK, 0.25),
    ("share", "50%", OK, 0.5),
    ("share", "0,5", OK, 0.5),
    ("share", "50", OK, 0.5),
    ("share", "18кв.м.от1038кв.м.", OK, 18 / 1038),
    ("share", "една втора", OK, 0.5),
    ("share", "една четвърт", OK, 0.25),
    ("share", "една чтвърт", OK, 0.25),
    ("share", "една/четв.", OK, 0.25),
    ("share", "пет–шести", OK, 5 / 6),
    ("share", "четири сто и осемдесети", OK, 4 / 180),
    ("share", "половината", OK, 0.5),
    ("share", "цялата", OK, 1.0),
    ("share", "целия имот", OK, 1.0),
    ("share", "едноличен собственик", OK, 1.0),
    ("share", "моя собственост", OK, 1.0),
    ("share", "всички", OK, 1.0),
    ("share", "да", OK, 1.0),
    ("share", "СИО", OK, "joint"),
    ("share", "CO", OK, "joint"),
    ("share", "семейна собственост", OK, "joint"),
    ("share", "при равни квоти", OK, "joint"),
    ("share", "наследтво", OK, "joint"),
    ("share", "ид. част", OK, "joint"),
    ("share", "ид . Част", OK, "part"),
    ("share", "различни", OK, "part"),
    ("share", "пълномощник", OK, "use"),
    ("share", "0", NONE, None),
    ("share", "Н/П", NONE, None),
    ("share", "110", INVALID, "looks like an area or amount, not a share"),
    ("share", "5554 кв.м.", INVALID, "looks like an area or amount, not a share"),
    ("share", "4/3", INVALID, "not a fraction"),
    ("share", "1200%", INVALID, "percentage over 100"),
    ("share", "Б.Петрова", INVALID, "a name, not a share"),
    ("share", "дарение", INVALID, "how it was acquired, not a share"),
    ("share", "София", INVALID, "a place, not a share"),
    ("share", "Сеат ибиза", INVALID, "not a share"),
    ("stake", "50%", OK, 0.5),
    ("stake", "5000 лв", OK, ("nominal", 5000)),
    ("stake", "5000", OK, ("nominal", 5000)),
    ("stake", "100 дяла", OK, ("count", 100)),
    ("stake", "два дяла", OK, ("count", 2)),
    ("stake", "З дяла", OK, ("count", 3)),
    ("stake", "един глас", OK, ("count", 1)),
    ("stake", "член", OK, "role"),
    ("stake", "НЯМАМ ДЯЛОВО УЧАСТИЕ", NONE, None),
    ("stake", "не съм представляваща", NONE, None),
    # ---- names, flags, text, private fields
    ("person", "Иван Петров Иванов", OK, None),
    ("person", "1111", INVALID, "not a name"),
    ("flag", "да", OK, True),
    ("flag", "не", OK, False),
    ("flag", "…", OK, False),
    ("flag", "ОББ", OK, "ОББ"),
    ("flag", "12500", OK, 12500),
    ("text", "Тойота", OK, None),
    ("text", "-", NONE, None),
    ("private", "-", EMPTY, None),
    ("private", "8001010000", UNKNOWN, None),
    # ---- property types
    ("property_type", "апартамент", OK, "apartment"),
    ("property_type", "Апаратмаент", OK, "apartment"),
    ("property_type", "партер-боксониера", OK, "apartment"),
    ("property_type", "общежитие", OK, "apartment"),
    ("property_type", "къща", OK, "house"),
    ("property_type", "къша", OK, "house"),
    ("property_type", "лятна-кухня", OK, "house"),
    ("property_type", "нива", OK, "land"),
    ("property_type", "нивва", OK, "land"),
    ("property_type", "зеля", OK, "land"),
    ("property_type", "неви - 2 бр.", OK, "land"),
    ("property_type", "етерично-маслена култура", OK, "land"),
    ("property_type", "параграф 4", OK, "land"),
    ("property_type", "ГРАЖНА КЛЕТКА", OK, "garage"),
    ("property_type", "АИПППДМ с две парко места", OK, "garage"),
    ("property_type", "ПМ", OK, "garage"),
    ("property_type", "хангар", OK, "farm_building"),
    ("property_type", "силажна яма", OK, "farm_building"),
    ("property_type", "Кокошарник", OK, "farm_building"),
    ("property_type", "маза", OK, "farm_building"),
    ("property_type", "Сайвант", OK, "farm_building"),
    ("property_type", "казан за ракия", OK, "farm_building"),
    ("property_type", "Телчарник за 100 телета", OK, "farm_building"),
    ("property_type", "механа", OK, "commercial"),
    ("property_type", "Амбулатория за стомаатологична помощ", OK, "commercial"),
    ("property_type", "недвижимо имущество", OK, "other"),
    ("property_type", "ДЕТСКИ КЪТ", OK, "other"),
    ("property_type", "произв.съор.фотов.29.7 kw", OK, "commercial"),
    ("property_type", "дентален център", OK, "commercial"),
    ("property_type", "фотоволтаична централа", OK, "commercial"),
    ("property_type", "метален павилион", OK, "commercial"),
    ("property_type", "урбанизирана територия", OK, "plot"),
    ("property_type", "00182.33.101", OK, "plot"),
    ("property_type", "право на плозване", OK, "rights"),
    ("property_type", "яэовир", OK, "other"),
    ("property_type", "Идеални части", OK, "other"),
    ("property_type", "София", INVALID, "a place, not a property type"),
    ("property_type", "Мария Иванова Петрова", INVALID, "a name, not a property type"),
    ("property_type", "дарение", INVALID, "how it was acquired, not a property type"),
    ("property_type", "ОСП", INVALID, "an unexplained abbreviation"),
    ("property_type", "осис", INVALID, "unreadable"),
    # ---- vehicles and machinery
    ("vehicle_type", "лек автомобил", OK, "car"),
    ("vehicle_type", "л. а.", OK, "car"),
    ("vehicle_type", "Фолцваген", OK, "car"),
    ("vehicle_type", "ТОИОТА РАВ 4", OK, "car"),
    ("vehicle_type", "Втомобил", OK, "car"),
    ("vehicle_type", "авмобил", OK, "car"),
    ("vehicle_type", "СУФ", OK, "car"),
    ("vehicle_type", "Х5", OK, "car"),
    ("vehicle_type", "730 D", OK, "car"),
    ("vehicle_type", "Грейт Уол", OK, "car"),
    ("vehicle_type", "ATB", OK, "motorcycle"),
    ("vehicle_type", "Педалетка", OK, "motorcycle"),
    ("vehicle_type", "мoтopнa лoдкa", OK, "boat"),  # Latin o, p and a
    ("vehicle_type", "Катамаран", OK, "boat"),
    ("vehicle_type", "Respo 750V501L199", OK, "trailer"),
    ("vehicle_type", "Транзит Конект 200", OK, "truck"),
    ("vehicle_type", "Хедер", OK, "machinery_type:harvester"),
    ("vehicle_type", "сухопътно", OK, "other"),
    ("vehicle_type", "микробус", OK, "bus"),
    ("vehicle_type", "самолет", OK, "aircraft"),
    ("vehicle_type", "трактор", OK, "machinery"),
    ("vehicle_type", "СО5643СН", INVALID, "a registration number, not a description"),
    ("vehicle_type", "ПСВТ-ВТВ", INVALID, "an unexplained abbreviation"),
    ("vehicle_type", "Вид на превозното", INVALID, "the column header, copied"),
    ("vehicle_type", "Петко Тодоров Костов", INVALID, "a name, not a vehicle type"),
    ("vehicle_type", "каварна", INVALID, "a place, not a vehicle type"),
    ("machinery_type", "трактор", OK, "tractor"),
    ("machinery_type", "Трактор-Ламборджини", OK, "tractor"),
    ("machinery_type", "Колесар", OK, "tractor"),
    ("machinery_type", "Двуредова силажирка", OK, "harvester"),
    ("machinery_type", "Ямокопател", OK, "implement"),
    ("machinery_type", "Фадрома", OK, "loader"),
    ("machinery_type", "АТV", OK, "loader"),  # Cyrillic А, Т and a Latin V
    ("machinery_type", "Плавателен съд лодка", OK, "vehicle"),
    ("machinery_type", "ремарке", OK, "trailer"),
    ("machinery_type", "Лентов транспортьор", OK, "other"),
    ("machinery_type", "ВОЛАН ЗА НАВИГАЦИЯ", OK, "other"),
    # ---- legal bases
    ("acq_basis", "покупко-продажба", OK, "purchase"),
    ("acq_basis", "kaufertrag", OK, "purchase"),
    ("acq_basis", "предв д-р", OK, "purchase"),
    ("acq_basis", "наследство", OK, "inheritance"),
    ("acq_basis", "насл.", OK, "inheritance"),
    ("acq_basis", "дарена от родител", OK, "gift"),
    ("acq_basis", "РЕКОНСТРУКЦИЯ", OK, "construction"),
    ("acq_basis", "вместо плащане на парично задължение", OK, "exchange"),
    ("acq_basis", "заключение на три вещи лица", OK, "court"),
    ("acq_basis", "50%съпр. Общност", OK, "marriage"),
    ("acq_basis", "създадена", OK, "company"),
    ("acq_basis", "друди", OK, "other"),
    ("acq_basis", "делба", OK, "division"),
    ("acq_basis", "реституция", OK, "restitution"),
    ("acq_basis", "приватизация", OK, "privatisation"),
    ("acq_basis", "право на ползване", OK, "rights"),
    ("acq_basis", "ЗАПЛАТИ", OK, None),
    ("acq_basis", "97.800 лв", INVALID, "an amount, not a description"),
    ("acq_basis", "Правно основание", INVALID, "the column header, copied"),
    ("disposal_basis", "продажба", OK, "sale"),
    ("disposal_basis", "отписан", OK, "scrap"),
    ("disposal_basis", "Съборена", OK, "scrap"),
    ("disposal_basis", "Влязъл в сила ПУП", OK, "other"),
    ("disposal_basis", "дарение", OK, "gift"),
    ("disposal_basis", "по златна линия", OK, "gift"),
    ("disposal_basis", "всички имоти", INVALID, "not a legal basis"),
    ("disposal_basis", "замяна", OK, "exchange"),
    ("disposal_basis", "делба", OK, "division"),
    ("disposal_basis", "апорт в капитала", OK, "company"),
    ("disposal_basis", "публична продан", OK, "court"),
    ("use_basis", "наем", OK, "rent"),
    ("use_basis", "наев", OK, "rent"),
    ("use_basis", "Анекс", OK, "rent"),
    ("use_basis", "безвъзмездно", OK, "free"),
    ("use_basis", "Ведомствено жилище на Народно събрание", OK, "free"),
    ("use_basis", "при децата", OK, "free"),
    ("use_basis", "родство", OK, "free"),
    ("use_basis", "лизинг", OK, "lease"),
    ("use_basis", "съсобственик", OK, "own"),
    ("use_basis", "узуфрукт", OK, "other"),
    ("use_basis", "7дни вгодината 1/52", OK, "other"),
    ("use_basis", "цл. 37ж от ЗСПЗЗ", OK, "reference"),
    ("use_basis", "да", INVALID, "a yes/no answer, not a description"),
    # ---- source of funds
    ("source", "спестявания", OK, "savings"),
    ("source", "спестени", OK, "savings"),
    ("source", "СП ЕСТЯВАНЕЯ", OK, "savings"),
    ("source", "spestqwaniq", OK, "savings"),
    ("source", "заплата", OK, "salary"),
    ("source", "3аплата", OK, "salary"),
    ("source", "азплата", OK, "salary"),
    ("source", "зяплятя", OK, "salary"),
    ("source", "командиривъчни", OK, "salary"),
    ("source", "Р.З.", OK, "salary"),
    ("source", "от предходни години", OK, "previously_declared"),
    ("source", "по т.10 и т.11 посочени по-горе", OK, "form_ref"),
    ("source", "ДЗПО", OK, "pension_fund"),
    ("source", "ПОК ,,ДОВЕРИЕ ,,", OK, "pension_fund"),
    ("source", "вноски от баба и дядо", OK, "gift"),
    ("source", "деца", OK, "gift"),
    ("source", "имотна сделка", OK, "sale"),
    ("source", "монетизиран канал в You Tube", OK, "business"),
    ("source", "авторкки права", OK, "business"),
    ("source", "супсидии", OK, "business"),
    ("source", "туристическо и краткосрочно настаняване", OK, "business"),
    ("source", "възст.сума автомоб.щета", OK, "insurance"),
    ("source", "преводи от изпълнително дело", OK, "court"),
    ("source", "със запорно съобщение", OK, "court"),
    ("source", "ВСКаса", OK, "loan"),
    ("source", "тотализатор", OK, "other"),
    ("source", "постъпления", OK, "business"),
    ("source", "агроеколгия", OK, "business"),
    ("source", 'ДФП "ДОВЕРИЕ"', OK, "pension_fund"),
    ("source", "социални помощи", OK, "benefits"),
    ("source", "наследство", OK, "inheritance"),
    ("source", "насл.", OK, "inheritance"),
    ("source", "Възстановени пътувания", OK, "repaid"),
    ("source", "покупка", OK, None),
    ("source", "ЗУЖВГМЖСВ", OK, "reference"),
    ("source", "0Иван Петров Иванов", OK, "named:person"),
    ("source", "НЕПРОЛОЖИМО", NONE, None),
    ("source", "Закрита на 04.11.2024г.", NONE, None),
    ("source", "неотносимо", NONE, None),
    ("property_type", "Няма нищо за деклариране, но изисква да се попълни редът!", NONE, None),
    ("source", "България", INVALID, "a place, not a source"),
    ("source", "БАФЛ", INVALID, "an unexplained abbreviation"),
    ("source", "не изтрива ред", INVALID, "a form hint, not a value"),
    ("source", "кяма", INVALID, "unreadable"),
    ("source", "ж", INVALID, "stray letters"),
    ("source", "2002г.", INVALID, "a year, not a description"),
    ("source", "1/3", INVALID, "a number, not a description"),
    # ---- liabilities and receivables
    ("debt_type", "потребителски кредит", OK, "consumer"),
    ("debt_type", "нредит", OK, "consumer"),
    ("debt_type", "редит", OK, "consumer"),
    ("debt_type", "Зяем", OK, "consumer"),
    ("debt_type", "заечм", OK, "consumer"),
    ("debt_type", "ипотечен кредит", OK, "mortgage"),
    ("debt_type", "к.к.", OK, "card"),
    ("debt_type", "Овърдрдрафт", OK, "overdraft"),
    ("debt_type", "овър драфт", OK, "overdraft"),
    ("debt_type", "Лизиг", OK, "lease"),
    ("debt_type", "ofhflf, pd .rprkh", OK, "lease"),  # "договор за лизинг" with the Latin layout on
    ("debt_type", "запор", OK, "court"),
    ("debt_type", "Сума по ГД 3458/2010 РС Ямбол", OK, "court"),
    ("debt_type", "ШКОДА СУПЕРБ", OK, "vehicle_type:car"),
    ("debt_type", "АПАРТАМЕНТ", OK, "property_type:apartment"),
    ("debt_type", "Биг банк", OK, "named:bank"),
    ("debt_type", "Взаимо-спомагателна каса БДЖ", OK, None),
    ("debt_type", "ИВАН ПЕТРОВ ИВАНОВ", OK, "named:person"),
    ("debt_type", "50000", INVALID, "a number, not a description"),
    ("debt_type", "закупуване на автомобил", OK, "purchase"),
    ("debt_type", "издръжка", OK, "other"),
    ("debt_type", "Енергийна ефективност", OK, "other"),
    ("debt_type", "KBCbanк", OK, "named:bank"),
    ("debt_basis", "договор за кредит", OK, "contract"),
    ("debt_basis", "диговор", OK, "contract"),
    ("debt_basis", "догоров", OK, "contract"),
    ("debt_basis", "довор", OK, "contract"),
    ("debt_basis", "Догов2ор", OK, "contract"),
    ("debt_basis", ".rprkhfl ofhflf,", OK, "contract"),
    ("debt_basis", "солидарен длъжник", OK, "contract"),
    ("debt_basis", "текущо потребление", OK, "purpose"),
    ("debt_basis", "Висше образование", OK, "purpose"),
    ("debt_basis", "43,2 Оборотни средства", OK, "purpose"),
    ("debt_basis", "4,5", OK, "interest_rate"),
    ("debt_basis", "СЛП и надбавка 18,8", OK, "interest_rate"),
    ("debt_basis", "2.25 ПЛП/ 16.03 ГПР", OK, "interest_rate"),
    ("debt_basis", "РЛП(0.08)+1.97", OK, "interest_rate"),
    ("debt_basis", "ДОА ОЛП+10", OK, "interest_rate"),
    ("debt_basis", "Ктрдит Л>П 4.9", OK, "interest_rate"),
    ("debt_basis", "променящ се", OK, "interest_rate"),
    ("debt_basis", "Основен", OK, "interest_rate"),
    ("debt_basis", "04LD012259", OK, "reference"),
    ("debt_basis", "6362139/23.08.2024", OK, "reference"),
    ("debt_basis", "В.гр.д.1940/25 САС", OK, "reference"),
    ("debt_basis", "разписка", OK, "other"),
    ("debt_basis", "дължимо", OK, "other"),
    ("debt_basis", "ДТП от 20.09.1011", OK, "other"),
    ("debt_basis", "не ми е известно", NONE, None),
    ("debt_basis", "##########", INVALID, None),  # a personal number, masked when read
    ("debt_basis", "за задължението,", INVALID, "the column header, copied"),
    ("debt_basis", "да", INVALID, "a yes/no answer, not a description"),
    ("claim_type", "заем", OK, "loan"),
    ("claim_type", "Довоговор 2007", OK, "other"),
    ("claim_type", "предоставен зае", OK, "loan"),
    ("claim_type", "р2р платформи", OK, "other"),
    ("claim_type", "Печалба от Тото 6 от 42", OK, "other"),
    ("claim_type", "застраховка", OK, "insurance"),
    ("claim_type", "остатък от продажна цена", OK, "sale"),
    ("claim_basis", "договор за заем", OK, "contract"),
    ("claim_basis", "дог.за врем.фин.помощ", OK, "contract"),
    ("claim_basis", "ДОХОД ОТ ИЗБОРНА ДЛЪЖНОСТ", OK, "work"),
    ("claim_basis", "неоснователно обогатяване", OK, "other"),
    ("claim_basis", "сума за послужване", OK, "contract"),
    ("claim_basis", "ТЗ", OK, "reference"),
    ("claim_basis", "ИД 293/2025", OK, "reference"),
    ("claim_basis", "по ИД", OK, "reference"),
    ("claim_basis", "Година-2013", INVALID, "a year, not a description"),
    # ---- income, securities, holdings, guarantees
    ("income_label", "трудови правоотношения", OK, "employment"),
    ("income_label", "46 НС", OK, "employment"),
    ("income_label", "ваучери за храна", OK, "benefits"),
    ("income_label", "Песия", OK, "benefits"),
    ("income_label", "Изплатени девиденти от дружества", OK, "other"),
    ("income_label", "средства по т. 11 от Финансовите правила на НС", OK, None),
    ("income_label", "Община Севлиево", OK, "other"),
    ("income_label", "извън тези за заеманата длъжност", OK, "employment_outside"),
    ("income_label", "едноличен търговец", OK, "sole_trader"),
    ("income_label", "стопанска дейност", OK, "business"),
    ("income_label", "наем", OK, "rent"),
    ("income_label", "продажба на имот", OK, "sale"),
    ("income_label", "селскостопанска продукция", OK, "farm"),
    ("income_label", "дарение", OK, "gift"),
    ("income_label", "НАП", OK, None),
    ("income_label", "5000", INVALID, "a number, not a description"),
    ("income_label", "2/3 за 2022г.", INVALID, "a number, not a description"),
    ("income_label", "аа3", INVALID, "stray characters"),
    ("security_type", "акции", OK, "shares"),
    ("security_type", "AAPL US0378331005", OK, "shares"),
    ("security_type", "Боново книжка", OK, "other"),
    ("security_type", "XETRA-Gold", OK, "other"),
    ("security_type", "Amundi Funds Pioneer funds", OK, "funds"),
    ("security_type", "Етер", OK, "crypto"),
    ("security_type", "Кеш", OK, "cash"),
    ("security_type", "Apple", OK, "issuer"),
    ("security_type", "2270 Амунди Асет Сълюшънс - Баланс", OK, "funds"),
    ("security_type", "TSLA", OK, None),
    ("security_type", "облигации", OK, "bonds"),
    ("security_type", "CFD", OK, "derivatives"),
    ("security_type", "мечи кол вертикал", OK, "derivatives"),
    ("security_type", "диагонал с путове", OK, "derivatives"),
    ("security_type", "земя", INVALID, "a property type, not a security type"),
    ("share_kind", "парична вноска", OK, "cash_contribution"),
    ("share_kind", "Строителна техника", OK, "in_kind"),
    ("share_kind", "дружествени дялове", OK, "shares"),
    ("share_kind", "00Д", OK, "shares"),
    ("share_kind", "ькции", OK, None),
    ("share_kind", "в ликвидация", OK, "shares"),
    ("share_kind", "Дестилерия", OK, "business"),
    ("share_kind", "Сеялка за есенни култури-Агромастер", OK, None),
    ("share_kind", '"СТАНДАРТ-БГ"', OK, "issuer"),
    ("share_kind", "инвестиционен фонд", OK, "fund"),
    ("share_kind", "сдружение", OK, "other"),
    ("guarantee_type", "ипотека", OK, "mortgage"),
    ("guarantee_type", "майчинство", OK, "other"),
    ("guarantee_type", "Челен товарач", OK, "machinery_type:loader"),
    ("guarantee_type", "особен залог", OK, "pledge"),
    ("guarantee_type", "поръчителство", OK, "surety"),
    # ---- places
    ("place", "гр. София, ж.к. Младост", OK, None),
    ("place", "с.Лесово", OK, None),
    ("place", "Сифия", OK, "софия"),
    ("place", "Пловидв", OK, "пловдив"),
    ("place", "гр-Ботгевград", OK, "ботевград"),
    ("place", "гр.В.Търново", OK, "велико търново"),
    ("place", "Ген.Тошево", OK, "генерал тошево"),
    ("place", "Г. Оряховиза", OK, "горна оряховица"),
    ("place", "с. Мосомище", OK, "settlement"),  # a village the gazetteer lacks
    ("place", "Солун, Гърция", OK, "abroad"),
    ("place", "Лас Вегас", OK, "abroad"),
    ("place", "секи Крапец", OK, "крапец"),
    ("place", "London", OK, "abroad"),
    ("place", "Слънчев бряг", OK, None),
    ("place", "в страната", OK, "bg"),
    ("place", "с.", NONE, None),
    ("place", "ул. ТЪРГОВСКА № 34", INVALID, "an address with no settlement"),
    ("municipality", "Елхово", OK, None),
    ("municipality", "Столична", OK, None),
    # ---- header fields
    ("DeclarationData/DeclarationDate", "14.05.2025", OK, "2025-05-14"),
    ("DeclarationData/DeclarationDate", "14052025", OK, "2025-05-14"),
    ("DeclarationData/DeclarationDate", "1305.2025", OK, "2025-05-13"),
    ("DeclarationData/DeclarationDate", "13.052026", OK, "2026-05-13"),
    ("DeclarationData/DeclarationDate", "14 май 2025", OK, "2025-05-14"),
    ("DeclarationData/DeclarationDate", "23.06..2025", OK, "2025-06-23"),
    ("DeclarationData/DeclarationDate", "23.IV.2025 г.", OK, "2025-04-23"),
    ("DeclarationData/DeclarationDate", "13.05.02025", OK, "2025-05-13"),
    ("DeclarationData/DeclarationDate", "5/14/2025", OK, "2025-05-14"),
    ("DeclarationData/DeclarationDate", "04.2024", OK, "2024-04"),
    ("DeclarationData/DeclarationDate", "Х", NONE, None),
    ("DeclarationData/DeclarationDate", "15.14.2026", INVALID, "not a valid date"),
    ("DeclarationData/DeclarationDate", "2024", INVALID, "not a date"),
    ("DeclarationData/ActData", "30.10.", OK, "--10-30"),
    ("DeclarationData/ActData", "13 май", OK, "--05-13"),
    ("DeclarationData/ActData", "октомври", OK, "--10"),
    ("DeclarationData/ActData", "изтекъл мандат", NONE, None),
    ("DeclarationData/ActData", "11", INVALID, "incomplete date"),
    ("DeclarationData/ControlHash", "A1B2C3D4E5F6", OK, None),
    ("DeclarationData/ControlHash", "Íåóñïåøíà Âàëèäàöèÿ", INVALID, "the form failed validation"),
    ("DeclarationData/NAOConclusion", "Доклад за съответствие/несъответствие", NONE, None),
    ("DeclarationData/NAOConclusion", "ОБЩИНСКИ СЪВЕТНИК", INVALID, "stray text, not an audit conclusion"),
    ("DeclarationData/DeclarationType", "Annualy", OK, None),
    ("DeclarationData/DeclarationType", "Monthly", UNKNOWN, None),
    ("DeclarationData/Year", "2024", OK, 2024),
    ("DeclarationData/Year", "20", INVALID, "not a year"),
    ("RegionalSettings/DecimalSeparator", ",", OK, None),
    ("Personal/Name", "Иван Петров Иванов", OK, None),
    ("Personal/Name", "0", INVALID, "not a name"),
    # downloaded after the first full pass
    ("use_basis", "ЗА ЖИВОТНИ", INVALID, "what it is used for, not a legal basis"),
    ("source", "насл,", OK, "inheritance"),
    ("source", "насл", OK, "inheritance"),
    ("source", "чужбина", OK, "salary"),  # earned abroad
    ("source", "мисии", OK, "salary"),  # pay for missions abroad
    ("source", "стаж", OK, "salary"),
    ("debt_type", "Аксес файненс", OK, "named:bank"),
    ("debt_basis", "ЮРОБЛАНК", OK, "named:bank"),
    ("debt_basis", "дагавар", OK, "contract"),
    ("property_type", "мапе", OK, "farm_building"),  # мазе
    ("share_kind", "акцее", OK, "shares"),
    ("vehicle_type", "ДЕСИСЛАВА ТОДОРОВА МИХОВА-ПЕНЕВА", INVALID, "a name, not a vehicle type"),
    ("vehicle_type", "Иванка Петрова Георгиева-Колева", INVALID, "a name, not a vehicle type"),  # not a tractor typo
    ("vehicle_type", "лично", INVALID, "a kind of ownership, not a type"),
    ("vehicle_type", "ВАЗ 2107", OK, "car"),
    ("machinery_type", "ъглошлайф", OK, "other"),
    ("machinery_type", "тех.везна", OK, "other"),
    ("machinery_type", "банцинг", OK, "other"),
    ("machinery_type", "присоб.торовнасяне", OK, "implement"),
    ("machinery_type", "връзвателен апарат", OK, "implement"),
    ("property_type", "Манипулационна", OK, "commercial"),  # rooms of a surgery used by the declarant
    ("property_type", "Чакалня", OK, "commercial"),
    ("property_type", "Санитарен възел", OK, "other"),
    ("property_type", "БУТИК ВЕСПРЕМ", OK, "commercial"),
    ("property_type", "лидавада", OK, "land"),
    ("claim_basis", "нереализирано", INVALID, "a status, not a legal basis"),
    ("claim_basis", "приход", OK, "claim_type:other"),
    ("claim_type", "приход", OK, "other"),
    ("debt_type", "Общо", INVALID, "a total row, not a type"),  # build.py leaves such rows out of the sums
    ("debt_type", "ВСИЧКО", INVALID, "a total row, not a type"),
    ("acq_basis", 'отделяне от МЦ"Зора"', OK, "company"),  # a spin-off
    ("property_type", "пар;ел", OK, "plot"),
    ("property_type", "№767", INVALID, "a number, not a description"),
    ("property_type", "парк", OK, "land"),
    ("property_type", "паркомясто", OK, "garage"),
    ("debt_basis", "рефитаткипате", INVALID, "unreadable"),
    ("debt_basis", "не го знам", NONE, None),
    ("debt_type", "-'Стр. 5'!O47:P", INVALID, "spreadsheet artefact"),  # a cell reference pasted from a sheet
    ("vehicle_type", "ЛИМУЗИНА", OK, "car"),
    ("acq_basis", "КА , съобразно процедура ПУП за установена разлика", OK, "restitution"),
    ("acq_basis", "Съсобественост", OK, "other"),
    ("source", "месечни такси", INVALID, "not a source of funds"),
    ("machinery_type", "Транспортна лента", OK, "other"),
    ("acq_basis", "основание", INVALID, "a word of the column header, not a value"),
    ("source", "Мярка 112", OK, "business"),  # an EU rural development measure (young farmers)
    ("source", "прихващане", OK, "other"),  # set off against a claim
    ("source", "от сестра и", OK, "gift"),
    ("acq_basis", "няма /обединяване/", OK, "restitution"),  # plots merged by the cadastre
    ("debt_basis", "НА 107,Рег 388/2016", OK, "reference"),
    ("machinery_type", "РАЗРОХВАЧ", OK, "implement"),
    ("use_basis", "залог", OK, "other"),
    ("debt_basis", "За мебели", INVALID, "what it was for, not a legal basis"),
    ("acq_basis", "Член на УС", INVALID, "a board seat, not a legal basis"),
    ("place", "Будапеща", OK, "abroad"),
    ("acq_basis", "конвентиране", OK, "company"),  # bonds converted into shares
    ("claim_basis", "квитанция", OK, "contract"),
    ("place", "Солт Лейк Сити", OK, "abroad"),
    ("property_type", "стол", INVALID, "furniture, not a property"),
    # the spouse and children named on a few forms of 2015-2016 (checked, never published)
    ("Spouse/Name", "Петя Иванова Петрова", OK, None),
    ("Spouse/EGN", "", EMPTY, None),
    ("Spouse/Citizenship", "българско", OK, None),
    ("Spouse/Divorced", "False", OK, None),
    ("Spouse/Parted", "True", OK, None),
    ("Children/No", "1.", OK, None),
    ("Children/Name", "Мария Иванова Петрова", OK, None),
    ("Children/EGN", "", EMPTY, None),
    # the 2015-2017 declarations (older form) and the last downloads
    ("property_type", "Компютърен клуб", OK, "commercial"),
    ("property_type", "гргаж", OK, "garage"),
    ("property_type", "парко", OK, "garage"),
    ("property_type", "пицария", OK, "commercial"),
    ("property_type", "за обществено хранене", OK, "commercial"),
    ("property_type", "газостанция", OK, "commercial"),
    ("property_type", "рафинерия", OK, "commercial"),
    ("property_type", "резачно", OK, "commercial"),
    ("property_type", "охл.компресорно", OK, "commercial"),
    ("property_type", "бетонов възел", OK, "commercial"),
    ("property_type", "открит ГСМ", OK, "commercial"),
    ("property_type", "Закусвалня", OK, "commercial"),
    ("property_type", "тютюносушилня с 6бр камери", OK, "farm_building"),
    ("property_type", "Зърносушилня", OK, "farm_building"),
    ("property_type", "люпилня", OK, "farm_building"),
    ("property_type", "дърварник", OK, "farm_building"),
    ("property_type", "битовка", OK, "farm_building"),
    ("property_type", "Хижа - Ловен дом", OK, "house"),
    ("property_type", "СЕМЕЕН ПАРАКЛИС", OK, "other"),
    ("property_type", "резервоар за вода", OK, "other"),
    ("property_type", "бригадирски лагер", OK, "other"),
    ("property_type", "трафобудка", OK, "other"),
    ("property_type", "септична яма", OK, "other"),
    ("property_type", "парц;ел", OK, "plot"),
    ("property_type", "1/2 ПЍИ", OK, "plot"),
    ("property_type", "Др.селищна тер.", OK, "plot"),
    ("property_type", "арапратемн", OK, "apartment"),  # scrambled "апартамент"
    ("property_type", "аралтнамент", OK, "apartment"),
    ("property_type", "зал.терит", OK, "land"),
    ("property_type", "ДР.СЕЛСКОСТ.Т.", OK, "land"),
    ("property_type", "др.сел.ст.тер.", OK, "land"),
    ("property_type", "дърв. пл.", OK, "land"),
    ("property_type", "траннасъждения", OK, "land"),
    ("property_type", "отдел 476 от ЛУП от 2002", OK, "land"),  # a forest unit of the forestry plan
    ("property_type", "нави", OK, "land"),
    ("property_type", "лазя", OK, "land"),
    ("property_type", "за горното", OK, "same_as_above"),
    ("property_type", "пппп", INVALID, "stray letters"),
    ("property_type", "Хавра", INVALID, "unreadable"),
    ("property_type", "ннниа", INVALID, "unreadable"),
    ("property_type", "ьрф?.тъу67тбб11121234567890", INVALID, "unreadable"),
    ("property_type", "Дора", INVALID, "a first name, not a property type"),
    ("property_type", "Айроди", INVALID, "a locality, not a property type"),
    ("property_type", "Връшка чука", INVALID, "a place, not a property type"),
    ("property_type", "Д СК", INVALID, "an unexplained abbreviation"),
    ("property_type", 'лек автомобил "Форд Фиеста"', INVALID, "a vehicle type, not a property type"),
    ("machinery_type", "Охладителен танк за съхранение на мляко", OK, "other"),
    ("machinery_type", "шнек за зърно", OK, "other"),
    ("machinery_type", "Сеноразбухвачка фераболи", OK, "implement"),
    ("machinery_type", "Ротационна четка", OK, "implement"),
    ("machinery_type", "Редосеалка", OK, "implement"),
    ("machinery_type", "пасивен лехообразувател", OK, "implement"),
    ("machinery_type", "Плук", OK, "implement"),
    ("machinery_type", "Картофовадачка", OK, "harvester"),
    ("machinery_type", "тикварка", OK, "harvester"),
    ("machinery_type", "Подбирач", OK, "harvester"),
    ("machinery_type", "Сено събилач", OK, "harvester"),
    ("machinery_type", "Зърнокамбайн", OK, "harvester"),
    ("machinery_type", "Нива", OK, "harvester"),  # the СК-5М "Нива" combine
    ("machinery_type", "Телехендлер", OK, "loader"),
    ("machinery_type", "Щаер", OK, "tractor"),
    ("vehicle_type", "Фият", OK, "car"),
    ("vehicle_type", "Акура на 10 години", OK, "car"),
    ("vehicle_type", "Щаер", OK, "machinery"),
    ("vehicle_type", "теглич", OK, "truck"),
    ("vehicle_type", "Ивеко", OK, "truck"),
    ("vehicle_type", "Атанас Петров Куковски", INVALID, "a name, not a vehicle type"),  # "вск" is not a bank here
    ("vehicle_type", "леу длйф;ф/р.", INVALID, "unreadable"),
    ("source", "също", OK, "same_as_above"),
    ("source", "изплатени от ФГВБ на 04.12.14г.", OK, "repaid"),  # the deposit guarantee fund, after КТБ
    ("source", "Иплатени от ФГВБ", OK, "repaid"),
    ("source", "ДМС - внесени 2007 г.", OK, "previously_declared"),
    ("source", "Provident Funt-OPCW", OK, "pension_fund"),
    ("source", "физическо лице /син/", OK, "gift"),
    ("source", "баща", OK, "gift"),
    ("source", "по Указ 56", OK, "business"),
    ("source", "Изтеглени суми от банк. с/ка", OK, "savings"),
    ("source", "лич(ни", OK, "savings"),
    ("source", "управител", OK, "salary"),
    ("source", "ИЗПЛАТЕНО КАСКО", OK, "insurance"),
    ("source", "НЕПОГАСЕН", OK, "other"),
    ("source", "ведомствен", OK, "other"),
    ("source", "-I44-Q44п", INVALID, "spreadsheet artefact"),
    ("guarantee_type", "Община - инвитро", OK, "other"),
    ("guarantee_type", "ПИ- 255 КВ.М/199,10", OK, "other"),
    ("guarantee_type", "ДВ. МЯСТО 750КВ.М.", OK, "other"),
    ("debt_basis", "заявление", OK, "contract"),
    ("debt_basis", "дпгпвпр", OK, "contract"),  # "договор" with о typed as п
    ("debt_basis", "съкретитоискател", OK, "contract"),
    ("debt_basis", "Дом за теб", OK, "contract"),  # a bank's housing loan
    ("debt_basis", "наказателни постановления", OK, "other"),
    ("debt_basis", "ДК13-00-2629/17-6-2013", OK, "reference"),
    ("debt_basis", "И.Д.1237/2014", OK, "reference"),
    ("debt_basis", "-E4", INVALID, "spreadsheet artefact"),
    ("claim_basis", "несъстоятелност", OK, "other"),
    ("claim_basis", "надвнесена сума", OK, "other"),
    ("claim_basis", "Възбрана", OK, "other"),
    ("claim_basis", "член СИК", OK, "work"),  # an election commission fee
    ("claim_basis", "ИД-1817/2011", OK, "reference"),
    ("claim_type", "залог", OK, "other"),
    ("claim_type", "КТБ/ Н/", OK, "named:bank"),
    ("acq_basis", "давн. Владеене", OK, "court"),
    ("acq_basis", "ДОВНАСЯНЕ", OK, "company"),
    ("acq_basis", "същото", OK, "same_as_above"),
    ("use_basis", "същото като в ред 1", OK, "same_as_above"),
    ("place", "Солтлейк Сити", OK, "abroad"),
    ("place", "ТИРАНА", OK, "abroad"),
    ("place", "БВТ", INVALID, "an unexplained abbreviation"),
    ("debt_type", "дов.управление", OK, "other"),
    ("debt_type", "такси", OK, "other"),
    ("debt_type", "Овер драфт", OK, "overdraft"),
    ("debt_type", "здшиефсшевянс ниеасш", INVALID, "unreadable"),
    ("security_type", "валута/лев", OK, "cash"),
    ("security_type", "временно удостоверение № 440/12.02.2015", OK, "shares"),
    ("share_kind", "левове", OK, "cash_contribution"),
    ("income_label", "Х Х Х", NONE, None),
    ("currency", "ВGN", OK, "BGN"),  # Cyrillic В
    ("flag", "#" * 120, INVALID, "spreadsheet artefact"),
    ("claim_type", "TBIbank", OK, "named:bank"),
    ("debt_basis", "Optimal leasing", OK, "contract"),
    ("debt_type", "Porsche Leasing", OK, "lease"),
    ("amount", "BG80BNBG96611020345678", INVALID, "an account number (IBAN), not an amount"),
]


def read(ftype, value, filed=2025):
    reader = F.READERS.get(ftype) or F.HEADER_READ[ftype]
    return reader(value, {"filed": filed})


class FieldReaders(unittest.TestCase):
    def test_cases(self):
        for ftype, value, status, want in CASES:
            with self.subTest(ftype=ftype, value=value):
                if value == "#" * 10:  # masked before any reader sees it: handled by the Checker
                    ck = F.Checker()
                    self.assertEqual(ck.value("f", ftype, value, {})[0], status)
                    continue
                got_status, got = read(ftype, value)
                self.assertEqual(got_status, status, f"{ftype} {value!r} -> {got_status} {got!r}")
                if want is None:
                    continue
                if isinstance(want, float) and isinstance(got, float):
                    self.assertAlmostEqual(got, want)
                elif isinstance(want, tuple):
                    self.assertEqual(got[0], want[0])
                    self.assertAlmostEqual(got[1], want[1])
                else:
                    self.assertEqual(got, want)

    def test_every_reader_has_a_case(self):
        covered = {c[0] for c in CASES}
        missing = [t for t in F.READERS if t not in covered] + [t for t in F.HEADER_READ if t not in covered and
                                                                  not t.startswith(("Personal/", "RegionalSettings/"))
                                                                  and t not in ("DeclarationData/EntryNumber",
                                                                                "DeclarationData/EntryDate",
                                                                                "DeclarationData/ReversalDeclaration",
                                                                                "DeclarationData/AgreementDate",
                                                                                "DeclarationData/ActNumber")]
        self.assertEqual(missing, [], "field types with no test case")

    def test_every_category_has_a_case(self):
        """Each category of each descriptive type is produced by at least one real value above."""
        produced = {(c[0], c[3]) for c in CASES if c[2] == OK}
        missing = [(ftype, cat) for ftype, rules in F.CATEGORIES.items() for cat, _ in rules
                   if (ftype, cat) not in produced]
        self.assertEqual(missing, [], "categories with no test case")


class Helpers(unittest.TestCase):
    def test_edit_distance_counts_swaps_once(self):
        self.assertEqual(F.lev("заплата", "заплата"), 0)
        self.assertEqual(F.lev("азплата", "заплата"), 1)
        self.assertEqual(F.lev("пловидв", "пловдив"), 1)
        self.assertEqual(F.lev("догоров", "договор"), 2)

    def test_spellings(self):
        self.assertIn("договор за лизинг", F.spellings("ofhflf, pd .rprkh"))
        self.assertIn("оод", F.spellings("00д"))
        self.assertIn("спестяванея", F.spellings("сп естяванея"))

    def test_none_words(self):
        for v in ("не", "няма", "-", "Х", "n/a", "н.п.", "0", "нямам такива", "без доход", "…"):
            with self.subTest(v=v):
                self.assertTrue(F.is_none(v))
        for v in ("наследство", "1", "да"):
            with self.subTest(v=v):
                self.assertFalse(F.is_none(v))

    def test_bank_codes_are_whole_words(self):
        self.assertEqual(F.named_counterparty("ДСК"), "bank")
        self.assertEqual(F.named_counterparty("кредит от ВСК Сила"), "bank")
        self.assertEqual(F.named_counterparty("Атанас Петров Куковски"), "person")  # "вск" inside a surname
        self.assertIsNone(F.named_counterparty("consulting"))  # "ing"

    def test_rate(self):
        self.assertTrue(F.is_rate("3% годишно"))
        self.assertFalse(F.is_rate("договор 2019"))
        self.assertFalse(F.is_rate("59,38 лева"))


DOC = """<?xml version="1.0" encoding="utf-8"?>
<PublicPerson>
  <ExportVersion>C1</ExportVersion>
  <Personal><Name>Иван Петров Иванов</Name><Position>Кмет</Position><Shoe>42</Shoe></Personal>
  <DeclarationData><Year>2024</Year><DeclarationType>Annualy</DeclarationType></DeclarationData>
  <Spouse><Name>Петя Иванова Петрова</Name><Pet>котка</Pet></Spouse>
  <Children><Row><No>1.</No><Name>Мария Иванова Петрова</Name><Toy>топка</Toy></Row><Shoe/></Children>
  <Tables>
    <Table Description="Право на собственост върху недвижими имоти">
      <Row><Cell Description="Вид на имота /правото/">апартамент</Cell><Cell Description="Цвят">син</Cell></Row>
      <Row><Cell Description="Вид на имота /правото/">кзщфйщ</Cell><Cell Description="Цвят"/><Cell>extra</Cell></Row>
    </Table>
    <Table Description="Колекция от марки"><Row><Cell Description="Марка">1</Cell></Row></Table>
  </Tables>
  <Pets/>
</PublicPerson>"""


class StructuralUnknowns(unittest.TestCase):
    """Anything the parser has no rule for is reported, never skipped."""

    def setUp(self):
        from build import table_kind
        self.ck = F.Checker()
        self.ck.check_root(ET.fromstring(DOC), table_kind, {"filed": 2025})
        self.found = {(f, v) for f, _, v in self.ck.unknown}

    def test_reported(self):
        for item in [("XML/Pets", "unexpected element"), ("Personal/Shoe", "unexpected element"),
                     ("Spouse/Pet", "unexpected element"), ("Children/Toy", "unexpected element"),
                     ("Children/Shoe", "unexpected element"), ("Table", "Колекция от марки"),
                     ("real_estate / Цвят", "column with no rule"),
                     ("real_estate / (extra cells)", "3 cells, 2 headers"),
                     ("real_estate / Вид на имота /правото/", "кзщфйщ")]:
            with self.subTest(item=item):
                self.assertIn(item, self.found)

    def test_known_values_not_reported(self):
        self.assertNotIn(("real_estate / Вид на имота /правото/", "апартамент"), self.found)
        self.assertEqual(self.ck.stats[("real_estate / Вид на имота /правото/", "property_type", OK)], 1)
        self.assertEqual(self.ck.stats[("Spouse/Name", "Spouse/Name", OK)], 1)
        self.assertEqual(self.ck.stats[("Children/Name", "Children/Name", OK)], 1)

    def test_export_versions(self):
        """C1 and A1 since 2018, B2 on a few early-2018 forms, none before that; anything else is reported."""
        from build import table_kind
        for ver, status in (("C1", OK), ("A1", OK), ("B2", OK), (None, OK), ("D7", UNKNOWN)):
            with self.subTest(ver=ver):
                doc = "<PublicPerson>" + (f"<ExportVersion>{ver}</ExportVersion>" if ver else "") + "</PublicPerson>"
                ck = F.Checker()
                ck.check_root(ET.fromstring(doc), table_kind, {"filed": 2016})
                self.assertEqual(ck.stats[("ExportVersion", "enum", status)], 1)

    def test_report_counts(self):
        rep = F.UnknownReport()
        rep.add(self.ck.stats, self.ck.unknown, "test")
        self.assertEqual(rep.total, len(self.ck.unknown))
        row = next(r for r in rep.rows() if r["field"] == "real_estate / Вид на имота /правото/")
        self.assertEqual((row[OK], row[UNKNOWN]), (1, 1))


class MaskedFormText(unittest.TestCase):
    """A few exports replace every letter of the form text with "_"; the text is recovered by its shape."""

    def setUp(self):
        from build import table_kind
        self.kind = table_kind

    def test_recovered(self):
        desc, heads = F.unmask_table("_____ __ ___________ _ __________ _____ _____",
                                     ["___. __ ___", "___ __ _____ /_______/", "__________: _______ ____",
                                      "____ __ ___________ /____/"], 2022, self.kind)
        self.assertEqual(desc, "Право на собственост и ограничени вещни права")
        self.assertEqual(heads, ["Ном. по ред", "Вид на имота /правото/", "Собственик: Идеална част",
                                 "Цена на придобиване /лева/"])

    def test_same_table_under_two_titles(self):
        """"Отчуждаване" and "Прехвърляне" have the same shape and both mean a disposal."""
        desc, _ = F.unmask_table("___________ __ ______ _ _________ _ __________ ___________ _ __________ _________",
                                 [], 2022, self.kind)
        self.assertEqual(self.kind(desc), "shares_sold")

    def test_left_masked_when_unsure(self):
        # лева or евро: forms filed in 2026 use both
        _, heads = F.unmask_table("_____ __ ___________ _ __________ _____ _____", ["____ __ ___________ /____/"],
                                  2026, self.kind)
        self.assertEqual(heads, ["____ __ ___________ /____/"])
        # a title no form has
        self.assertEqual(F.unmask_table("_____ __ _____", [], 2022, self.kind)[0], "_____ __ _____")

    def test_unmasked_text_untouched(self):
        self.assertEqual(F.unmask_table("Банкови  сметки", ["Размер"], 2022, self.kind), ("Банкови сметки", ["Размер"]))

    def test_column_from_the_same_kind_of_table_only(self):
        """A column missing from its own title is looked for in other titles of the same table, never elsewhere."""
        # "Прехвърлител: Идеална част" (of the disposals table) has this shape, but this is a property table
        _, heads = F.unmask_table("_____ __ ___________ _ __________ _____ _____", ["____________: _______ ____"],
                                  2022, self.kind)
        self.assertEqual(heads, ["____________: _______ ____"])


if __name__ == "__main__":
    unittest.main()
