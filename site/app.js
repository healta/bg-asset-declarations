'use strict';
/* Asset declarations of Bulgarian public officials — static single-page site.
 * Data files are produced by scripts/build.py into ./data/.
 * All money in the data files is in euro; the lev view multiplies by the fixed rate. */

const BGN_PER_EUR = 1.95583;
const POLITICAL = ['president', 'mp', 'mep', 'government', 'regional', 'local', 'party'];
const GROUPS = [...POLITICAL, 'judiciary', 'officials', 'companies'];
const TYPE_KEYS = ['annual', 'exit', 'exit2', 'entry', 'change'];   // index = type code in rank rows
const METRIC_KIND = {
  inc: 'money', inc_s: 'money', inc_p: 'money', sal: 'money', bank: 'money', cash: 'money', funds: 'money', sav: 'money',
  recv: 'money', debt: 'money', sec: 'money', shr: 'money', fin: 'money', re_n: 'count', land_n: 'count',
  re_v: 'money', land: 'area', veh_n: 'count', veh_v: 'money', shr_n: 'count', net: 'money',
};
const RANK_METRICS = ['inc', 'inc_s', 'inc_p', 'sal', 'sav', 'bank', 'cash', 'funds', 'recv', 'debt', 'fin', 'shr', 'sec',
  'net', 're_n', 're_v', 'land_n', 'land', 'veh_n', 'veh_v'];
const DEFAULT_COLS = ['inc', 'sal', 'sav', 'debt', 're_n', 'veh_n', 'net'];
const YEAR_COLS = ['inc', 'sal', 'bank', 'sav', 'debt', 'fin', 're_n', 'land_n', 'veh_n', 'net'];
const PAGE_SIZES = [50, 100, 250, 500];
const REGISTER = 'https://register.cacbg.bg';

/* ------------------------------------------------------------------ i18n */
const L = {
  bg: {
    brand: 'Имущество на политиците', brand_sub: 'декларации 2015–2026',
    nav_rank: 'Класации', nav_about: 'Методика', nav_regions: 'Региони', nav_outliers: 'Отклонения',
    search_ph: 'Търсене по име…',
    no_results: 'Няма резултати', loading: 'Зареждане…', error: 'Грешка при зареждане на данните',
    household: 'Стойностите са за домакинството: декларатора, съпруга/та и ненавършилите пълнолетие деца.',
    filters: 'Филтри', reset: 'Изчисти',
    f_year: 'Година', f_group: 'Кои лица', f_type: 'Вид декларация', f_metric: 'Класиране по', f_text: 'Име, институция или длъжност',
    f_role: 'Длъжност', f_prov: 'Област', f_muni: 'Община', f_min: 'Поне', f_kind: 'Вид отклонение',
    f_stat: 'Показател за региона', f_level: 'Ниво', f_minn: 'Регион с поне … декларации',
    g_pol: 'Всички политици', g_all: 'Всички в регистъра',
    t_a: 'Само ежегодни', t_any: 'Всички видове (по 1 на лице)',
    all_roles: 'Всички длъжности', all_regions: 'Цялата страна', all_munis: 'Всички общини', all_years: 'Всички години', all_kinds: 'Всички видове',
    st_median: 'Медиана', st_mean: 'Средно', st_max: 'Максимум', n_decl: 'Декларации', st_top: 'Най-висока',
    lvl_prov: 'Области', lvl_muni: 'Общини', no_data: 'няма данни',
    cols: 'Колони', cmp_with: 'Промяна спрямо', no_cmp: 'без сравнение', per_page: 'На ред', csv: 'CSV',
    col_rank: '№', col_name: 'Име', col_place: 'Място', col_year: 'Година', col_type: 'Вид', col_n: 'Брой', col_region: 'Регион',
    col_delta: y => `Промяна от ${y}`, col_what: 'Какво', col_value: 'Стойност', col_ref: 'Сравнение',
    prev: '‹', next: '›', first: 'Първа страница', last: 'Последна страница',
    page_of: (a, b, n) => `${a}–${b} от ${n}`,
    year_open: '(непълна)',
    year_incomplete: y => `Ежегодните декларации за ${y} г. се подават до 15 май ${y + 1} г. — засега има основно декларации при встъпване и напускане.`,
    sal_pre2018: 'До 2018 г. формулярът не включва заплатата за заеманата длъжност, затова „Заплата“ за тези години е само трудов доход извън нея.',
    decl_for: y => `декларация за ${y} г.`,
    p_aliases: 'Изписва се и като', p_none: 'Няма декларации за имущество (само за интереси).',
    p_same_name: 'Декларациите са обединени по пълно име. Ако двама души имат едно и също име, данните им може да са смесени — проверете длъжностите.',
    p_chart_hint: 'Щракнете върху заглавие на колона, за да го покажете на графиката; върху година — за да отворите декларацията.',
    tab_sum: 'По години', chart: 'Графика', flags: 'отклонения', tab_decl: 'Декларации', tab_cmp: 'Сравнение на две години', back: 'Назад',
    filed: 'подадена', original: 'Оригинал ↗', corr: 'коригираща', chk: 'проверка: несъответствие', eur_form: 'в евро',
    as_declared: 'Суми както са декларирани (без превръщане)',
    cell_declared: v => `Декларирано: ${v}`,
    cell_computed: 'Равностойността не е попълнена — изчислена е от сумата и валутата.',
    cell_unread: 'Сумата не може да се разчете и не е в общите стойности.',
    money_note: 'Сумите в лева и във валута са превърнати по курса към края на годината на декларацията. Посочете сума, за да видите оригинала.',
    warn_rows: 'Някои суми не можаха да се разчетат и не са включени в общите стойности:',
    warn_calls: 'Редове, при които сумата и равностойността не си съответстват (в сбора е взета по-ниската стойност):',
    form_failed: 'Формулярът на регистъра е отбелязал тази декларация с „Неуспешна валидация“ при подаването ѝ.',
    not_found: 'Лицето не е намерено.', unit_area: 'дка',
    about_title: 'Методика и източници',
    regions_title: 'Сравнение по региони',
    regions_lede: 'Ежегодните декларации за избраната година, по областта или общината на длъжността. Щракнете върху регион, за да видите хората в него.',
    regions_few: (n, mn) => `${n} ${n === 1 ? 'регион' : 'региона'} с по-малко от ${mn} декларации не ${n === 1 ? 'е оцветен' : 'са оцветени'} и не ${n === 1 ? 'е' : 'са'} в таблицата.`,
    people_in: 'Най-високи стойности в страната', open_in_rank: 'Отвори в класацията →', clear_sel: 'Цялата страна',
    outliers_title: 'Отклонения',
    outliers_lede: 'Автоматично открити декларации, които се отличават. Отклонението не е доказателство за нередност — често е наследство, продажба на имот или грешка при попълване.',
    kinds_help: 'Как се откриват',
    p_compare: 'Сравнение на две години', cmp_from: 'От', cmp_to: 'До', cmp_delta: 'Промяна',
    cmp_income: (a, b, v) => `Деклариран доход на домакинството за ${a + 1}–${b}: ${v}.`,
    cmp_missing: n => `(${n} ${n === 1 ? 'година няма' : 'години нямат'} декларация и не са включени.)`,
    cmp_change: (s, n) => `Промяна на спестяванията: ${s}; на декларирания нетен капитал: ${n}.`,
    cmp_exceeds: 'спестяванията са нараснали повече от декларирания доход',
    cmp_new_props: y => `Имоти и земи, които са само в ${y}`, cmp_gone_props: y => `Имоти и земи, които липсват в ${y}`,
    cmp_new_veh: y => `Превозни средства, които са само в ${y}`, cmp_gone_veh: y => `Превозни средства, които липсват в ${y}`,
    cmp_items_note: 'Имотите и колите се сравняват по вид, място, площ и марка, както са изписани — различно изписване може да изглежда като промяна.',
  },
  en: {
    brand: "BG Politicians' Assets", brand_sub: 'declarations 2015–2026',
    nav_rank: 'Rankings', nav_about: 'Methodology', nav_regions: 'Regions', nav_outliers: 'Outliers',
    search_ph: 'Search by name…',
    no_results: 'No results', loading: 'Loading…', error: 'Could not load the data',
    household: 'Values are per household: the declarant, their spouse and minor children.',
    filters: 'Filters', reset: 'Clear',
    f_year: 'Year', f_group: 'Who', f_type: 'Declaration type', f_metric: 'Rank by', f_text: 'Name, institution or position',
    f_role: 'Role', f_prov: 'Province', f_muni: 'Municipality', f_min: 'At least', f_kind: 'Kind of outlier',
    f_stat: 'Regional statistic', f_level: 'Level', f_minn: 'Regions with at least … declarations',
    g_pol: 'All politicians', g_all: 'Everyone in the register',
    t_a: 'Annual only', t_any: 'Any type (1 per person)',
    all_roles: 'All roles', all_regions: 'Whole country', all_munis: 'All municipalities', all_years: 'All years', all_kinds: 'All kinds',
    st_median: 'Median', st_mean: 'Average', st_max: 'Maximum', n_decl: 'Declarations', st_top: 'Highest',
    lvl_prov: 'Provinces', lvl_muni: 'Municipalities', no_data: 'no data',
    cols: 'Columns', cmp_with: 'Change since', no_cmp: 'no comparison', per_page: 'Rows', csv: 'CSV',
    col_rank: '#', col_name: 'Name', col_place: 'Place', col_year: 'Year', col_type: 'Type', col_n: 'Count', col_region: 'Region',
    col_delta: y => `Change since ${y}`, col_what: 'What', col_value: 'Value', col_ref: 'Compared with',
    prev: '‹', next: '›', first: 'First page', last: 'Last page',
    page_of: (a, b, n) => `${a}–${b} of ${n}`,
    year_open: '(incomplete)',
    year_incomplete: y => `Annual declarations for ${y} are filed by 15 May ${y + 1}; so far there are mostly declarations on taking or leaving office.`,
    sal_pre2018: "Before 2018 the form left out the salary of the public position itself, so 'Salary' for those years is employment income outside it.",
    decl_for: y => `${y} declaration`,
    p_aliases: 'Also written as', p_none: 'No asset declarations (interests only).',
    p_same_name: 'Declarations are matched by full name. If two people share a name their data may be mixed — check the positions.',
    p_chart_hint: 'Click a column heading to chart it; click a year to open that declaration.',
    tab_sum: 'By year', chart: 'Chart', flags: 'outliers', tab_decl: 'Declarations', tab_cmp: 'Compare two years', back: 'Back',
    filed: 'filed', original: 'Original ↗', corr: 'correction', chk: 'audit: discrepancy', eur_form: 'in euro',
    as_declared: 'Amounts as declared (not converted)',
    cell_declared: v => `As declared: ${v}`,
    cell_computed: 'The equivalent was left blank; it is worked out from the amount and the currency.',
    cell_unread: 'The amount could not be read and is not in the totals.',
    money_note: 'Amounts in leva and foreign currency are converted at the rate at the end of the declaration year. Point at an amount to see the original.',
    warn_rows: 'Some amounts could not be read and are left out of the totals:',
    warn_calls: 'Rows where the amount and its equivalent do not match (the lower value is used in the totals):',
    form_failed: 'The register’s form marked this declaration “validation failed” when it was filed.',
    not_found: 'Person not found.', unit_area: 'dka',
    about_title: 'Methodology and sources',
    regions_title: 'Regional comparison',
    regions_lede: 'Annual declarations for the chosen year, by the province or municipality of the position. Click a region to see the people in it.',
    regions_few: (n, mn) => `${n} ${n === 1 ? 'region' : 'regions'} with fewer than ${mn} declarations ${n === 1 ? 'is' : 'are'} not coloured or listed.`,
    people_in: 'Highest values nationwide', open_in_rank: 'Open in rankings →', clear_sel: 'Whole country',
    outliers_title: 'Outliers',
    outliers_lede: 'Declarations that stand out, found automatically. An outlier is not proof of wrongdoing: it is often an inheritance, a property sale or a typing error.',
    kinds_help: 'How they are found',
    p_compare: 'Compare two years', cmp_from: 'From', cmp_to: 'To', cmp_delta: 'Change',
    cmp_income: (a, b, v) => `Household income declared for ${a + 1}–${b}: ${v}.`,
    cmp_missing: n => `(${n} ${n === 1 ? 'year has' : 'years have'} no declaration and ${n === 1 ? 'is' : 'are'} not included.)`,
    cmp_change: (s, n) => `Change in savings: ${s}; in declared net worth: ${n}.`,
    cmp_exceeds: 'savings grew by more than the declared income',
    cmp_new_props: y => `Property and land only in ${y}`, cmp_gone_props: y => `Property and land no longer in ${y}`,
    cmp_new_veh: y => `Vehicles only in ${y}`, cmp_gone_veh: y => `Vehicles no longer in ${y}`,
    cmp_items_note: 'Property and vehicles are matched by type, place, area and make as typed, so a different spelling can look like a change.',
  },
};
const GROUP_LABEL = {
  bg: { president: 'Президент и вицепрезидент', mp: 'Народни представители', mep: 'Евродепутати',
    government: 'Министри, зам.-министри, кабинети', regional: 'Областни управители', local: 'Кметове и общински съветници',
    party: 'Ръководства на партии', judiciary: 'Съдебна власт', officials: 'Други висши длъжности',
    companies: 'Държавни и общински дружества, болници' },
  en: { president: 'President & Vice President', mp: 'Members of Parliament', mep: 'Members of the European Parliament',
    government: 'Ministers, deputies, political cabinets', regional: 'Regional governors', local: 'Mayors & municipal councillors',
    party: 'Party leadership', judiciary: 'Judiciary', officials: 'Other senior officials',
    companies: 'State & municipal companies, hospitals' },
};
const METRIC_LABEL = {
  bg: { inc: 'Доходи (домакинство)', inc_s: 'Доходи на декларатора', inc_p: 'Доходи на съпруг/а',
    sal: 'Заплата (трудови доходи на декларатора)', bank: 'Банкови сметки',
    cash: 'Налични пари', funds: 'Фондове и пенсионни вложения', sav: 'Спестявания (пари, сметки, фондове)',
    recv: 'Вземания', debt: 'Задължения', sec: 'Ценни книжа (цена)', shr: 'Дялове в дружества',
    fin: 'Нетни финансови активи', net: 'Деклариран нетен капитал*', re_n: 'Имоти (брой)', re_v: 'Имоти и земи (цена на придобиване)',
    land_n: 'Земеделски земи (брой)', land: 'Земеделски земи (декари)', veh_n: 'Превозни средства (брой)',
    veh_v: 'Превозни средства (цена)', shr_n: 'Дружества и ценни книжа (брой)' },
  en: { inc: 'Income (household)', inc_s: "Declarant's income", inc_p: "Spouse's income",
    sal: "Salary (declarant's employment income)", bank: 'Bank accounts',
    cash: 'Cash', funds: 'Investment & pension funds', sav: 'Savings (cash, bank, funds)',
    recv: 'Receivables', debt: 'Debts', sec: 'Securities (at cost)', shr: 'Company shares',
    fin: 'Net financial assets', net: 'Declared net worth*', re_n: 'Properties (count)', re_v: 'Property & land (purchase price)',
    land_n: 'Land plots (count)', land: 'Agricultural land (decares)', veh_n: 'Vehicles (count)',
    veh_v: 'Vehicles (purchase price)', shr_n: 'Companies & securities (count)' },
};
// Column headings (the full label is in the heading's tooltip).
const SHORT_LABEL = {
  bg: { inc: 'Доходи', inc_s: 'Доход декл.', inc_p: 'Доход съпр.', sal: 'Заплата', sav: 'Спестявания', bank: 'Банки',
    cash: 'В брой', funds: 'Фондове', recv: 'Вземания', debt: 'Задължения', fin: 'Фин. активи', shr: 'Дялове',
    sec: 'Ценни книжа', net: 'Нетен капитал*', re_n: 'Имоти', re_v: 'Имоти (цена)', land_n: 'Земи', land: 'Земя, дка',
    veh_n: 'Превозни ср.', veh_v: 'Превозни ср. (цена)', shr_n: 'Дружества' },
  en: { inc: 'Income', inc_s: 'Declarant inc.', inc_p: 'Spouse inc.', sal: 'Salary', sav: 'Savings', bank: 'Bank',
    cash: 'Cash', funds: 'Funds', recv: 'Receivables', debt: 'Debts', fin: 'Net financial', shr: 'Shares',
    sec: 'Securities', net: 'Net worth*', re_n: 'Properties', re_v: 'Property (price)', land_n: 'Land plots', land: 'Land, dka',
    veh_n: 'Vehicles', veh_v: 'Vehicles (price)', shr_n: 'Companies' },
};
const ROLE_LABEL = {
  bg: { mayor: 'Кмет на община', deputy_mayor: 'Заместник-кмет', village_mayor: 'Кмет на кметство', district_mayor: 'Кмет на район',
    council_chair: 'Председател на общински съвет', councillor: 'Общински съветник', chief_architect: 'Главен архитект',
    governor: 'Областен управител', deputy_governor: 'Заместник областен управител', mp: 'Народен представител', mep: 'Евродепутат',
    pm: 'Министър-председател', deputy_pm: 'Вицепремиер', minister: 'Министър', deputy_minister: 'Заместник-министър',
    judge: 'Съдия', prosecutor: 'Прокурор', investigator: 'Следовател', rector: 'Ректор', exec_director: 'Изпълнителен директор',
    board_member: 'Член на съвет / борд', director: 'Директор', manager: 'Управител', secretary: 'Секретар', chair: 'Председател',
    head: 'Началник / ръководител', school_head: 'Директор на училище', kindergarten_head: 'Директор на детска градина',
    hospital_head: 'Ръководител на болница', other: 'Друга длъжност' },
  en: { mayor: 'Mayor (municipality)', deputy_mayor: 'Deputy mayor', village_mayor: 'Village mayor', district_mayor: 'District mayor',
    council_chair: 'Council chair', councillor: 'Municipal councillor', chief_architect: 'Chief architect',
    governor: 'Regional governor', deputy_governor: 'Deputy regional governor', mp: 'Member of Parliament', mep: 'MEP',
    pm: 'Prime Minister', deputy_pm: 'Deputy Prime Minister', minister: 'Minister', deputy_minister: 'Deputy minister',
    judge: 'Judge', prosecutor: 'Prosecutor', investigator: 'Investigator', rector: 'Rector', exec_director: 'Executive director',
    board_member: 'Board member', director: 'Director', manager: 'Manager', secretary: 'Secretary', chair: 'Chair',
    head: 'Head of unit', school_head: 'School head', kindergarten_head: 'Kindergarten head',
    hospital_head: 'Hospital head', other: 'Other position' },
};
const KIND_OUT = {
  bg: { peer: ['Над колегите', 'стойност много над медианата на хората със същата длъжност в същата област (за народни представители и министри — в цялата страна), в същата година.'],
    wealth: ['Спестявания спрямо доход', 'спестявания над 250 000 €, равни на поне 15 години деклариран доход на домакинството. Декларации без деклариран доход не се сравняват.'],
    growth: ['Ръст над дохода', 'спестяванията (или декларираният нетен капитал) нарастват повече от целия деклариран доход между двете декларации. Периоди без деклариран доход не се сравняват.'],
    spike: ['Еднократен скок', 'стойност поне 20 пъти над предходната и следващата година — най-често грешка при попълване (напр. сума в стотинки).'] },
  en: { peer: ['Above peers', 'far above the median of people in the same role and province (nationwide for MPs and ministers) in the same year.'],
    wealth: ['Savings vs income', 'savings over €250,000, worth at least 15 years of the household’s declared income. Declarations with no declared income are not compared.'],
    growth: ['Growth beyond income', 'savings (or declared net worth) grew by more than all income declared between the two declarations. Periods with no declared income are not compared.'],
    spike: ['One-year spike', 'a value at least 20 times the year before and the year after — usually a typing error (e.g. an amount in stotinki).'] },
};
const TYPE_LABEL = {
  bg: { annual: 'Ежегодна', entry: 'При встъпване', exit: 'При напускане', exit2: 'Втора финална', change: 'За промяна', interests: 'Интереси' },
  en: { annual: 'Annual', entry: 'On taking office', exit: 'On leaving office', exit2: 'Second final', change: 'Change', interests: 'Interests' },
};
const KIND_LABEL = {
  bg: { real_estate: 'Недвижими имоти', land: 'Земеделски земи и гори', re_used: 'Ползвани чужди имоти', re_sold: 'Прехвърлени имоти',
    vehicles: 'Моторни превозни средства', machinery: 'Земеделска и горска техника', boats: 'Плавателни и летателни средства',
    veh_other: 'Други превозни средства', veh_used: 'Ползвани чужди превозни средства', veh_sold: 'Прехвърлени превозни средства',
    cash: 'Налични пари', bank: 'Банкови сметки', receivables: 'Вземания', liabilities: 'Задължения',
    funds: 'Инвестиционни и пенсионни фондове', securities: 'Ценни книжа', shares: 'Дялове в дружества',
    shares_sold: 'Прехвърлени дялове', income: 'Доходи', guarantees: 'Обезпечения', expenses: 'Разходи, платени от други',
    early_repay: 'Произход на средства за предсрочно погасяване', int_companies: 'Участие в търговски дружества',
    int_boards: 'Управление и контрол на дружества', int_sole: 'Едноличен търговец', int_contracts: 'Договори със свързани лица',
    int_related: 'Свързани лица', other: 'Друго' },
  en: { real_estate: 'Real estate', land: 'Agricultural land & forests', re_used: "Others' property in use", re_sold: 'Property transferred',
    vehicles: 'Motor vehicles', machinery: 'Farm & forestry machinery', boats: 'Boats & aircraft',
    veh_other: 'Other vehicles', veh_used: "Others' vehicles in use", veh_sold: 'Vehicles transferred',
    cash: 'Cash', bank: 'Bank accounts', receivables: 'Receivables', liabilities: 'Debts',
    funds: 'Investment & pension funds', securities: 'Securities', shares: 'Company shares',
    shares_sold: 'Shares transferred', income: 'Income', guarantees: 'Guarantees', expenses: 'Expenses paid by others',
    early_repay: 'Source of funds for early loan repayment', int_companies: 'Holdings in companies',
    int_boards: 'Management & board roles', int_sole: 'Sole trader', int_contracts: 'Contracts with related parties',
    int_related: 'Related persons', other: 'Other' },
};
// English for the original Bulgarian column headers (first match wins), used in EN mode only.
const HDR_EN = [
  ['Разгъната застроена площ', 'Built-up area'], ['Площ', 'Area'], ['Вид на имота', 'Property type'], ['Вид на имуществото', 'Asset type'],
  ['Местонахождение', 'Location'], ['Община', 'Municipality'], ['Година на сключване', 'Contract year'], ['Година', 'Year acquired'],
  ['Име: собствено, бащино, фамилно', 'Name'], ['Идеална част', 'Share'], ['Цена на придобиването', 'Purchase price'],
  ['Цена на придобиване', 'Purchase price'], ['Цена по договор', 'Contract price'], ['Цена на сделката', 'Sale price'],
  ['Цена на отчужд', 'Sale price'], ['Правно основание', 'Legal basis'], ['Произход на средствата', 'Source of funds'],
  ['Размер на дяловото участие', 'Stake size'], ['Стойност на дяловото участие', 'Stake value'], ['Размер на обезпечението', 'Amount'],
  ['Размер', 'Amount'], ['Вид на валутата', 'Currency'], ['Равностойност', 'Equivalent'], ['В страната', 'In Bulgaria'],
  ['В чужбина', 'Abroad'], ['Марка', 'Make / model'], ['Вид на превозното средство', 'Vehicle type'],
  ['Вид на земеделската', 'Machinery type'], ['Видове доход от', 'Income type'], ['На декларатора', 'Declarant'],
  ['На съпруга', 'Spouse / partner'], ['Наименование на дружеството', 'Company'], ['Наименование на ЕТ', 'Trade name'],
  ['Седалище', 'Registered seat'], ['Емитент', 'Issuer'], ['Брой', 'Number'], ['Вид на ценните', 'Security type'],
  ['Ценни книжа', 'Securities'], ['и/или пари', 'and/or cash'], ['Вид  на вземането', 'Receivable type'], ['Вид на вземането', 'Receivable type'],
  ['Вид  на задължението', 'Liability type'], ['Вид на задължението', 'Liability type'], ['Към банки', 'To banks'],
  ['Към физически', 'To persons / companies'], ['От местни', 'From residents'], ['От чуждестранни', 'From non-residents'],
  ['Вид на обезпечението', 'Guarantee type'], ['От декларатора', 'By declarant'], ['В полза на декларатора', 'For declarant'],
  ['От съпруг', 'By spouse / children'], ['В полза на съпруг', 'For spouse / children'], ['Вид на разхода', 'Expense type'],
  ['За чия сметка', 'Paid by'], ['Дружество', 'Company'], ['Участие', 'Role'], ['Предмет на дейност', 'Business'],
  ['Трите имена', 'Person'], ['Предмет на договора', 'Contract subject'], ['Област на дейност', 'Field of activity'],
];
const PARENT_EN = [['Собственик или титуляр', 'Owner'], ['Собственик', 'Owner'], ['Ползвател', 'User'], ['Прехвърлител', 'Transferor'],
  ['Титуляр на влога', 'Account holder'], ['Титуляр', 'Holder'], ['Поверени', 'With investment firm'], ['Характер', 'Nature'],
  ['Разходите са направени', 'Expense'], ['Размер на дохода', 'Income']];
const INCOME_EN = [['извън тези за заеманата длъжност', 'Employment outside the position'], ['от трудови доходи', 'Employment income'],
  ['едноличен търговец', 'Sole-trader business'], ['друга стопанска дейност', 'Other business activity'],
  ['наем', 'Rent or leasing of property / rights'], ['прехвърляне на права', 'Sale of rights or property'],
  ['други източници', 'Other sources (art. 35 PITA)'], ['непреработена', 'Unprocessed farm produce']];

const S = {
  lang: localStorage.getItem('lang') || ((navigator.language || '').toLowerCase().startsWith('bg') ? 'bg' : 'en'),
  cur: localStorage.getItem('cur') || 'EUR',
  raw: localStorage.getItem('raw') === '1',   // declaration tables: amounts as declared instead of converted
  meta: null, strings: null, people: null, years: {}, person: null, back: '',
};
const t = (k, ...a) => { const v = L[S.lang][k]; return typeof v === 'function' ? v(...a) : (v ?? k); };
const $ = (sel, el = document) => el.querySelector(sel);

/* Build DOM safely: strings become text nodes, never HTML. */
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === 'class') el.className = v;
      else if (k === 'text') el.textContent = v;
      else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? '' : v);
    }
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}
const svgNS = 'http://www.w3.org/2000/svg';
function s(tag, attrs, ...kids) {
  const el = document.createElementNS(svgNS, tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v); else if (k === 'text') el.textContent = v; else el.setAttribute(k, v);
  }
  for (const kid of kids.flat()) if (kid) el.append(kid);
  return el;
}

async function getJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${r.status} ${url}`);
  return r.json();
}
const norm = x => (x || '').toLowerCase().replace(/ѝ/g, 'и').replace(/\s+/g, ' ').trim();
const str = i => (S.strings && S.strings[i]) || '';
const debounce = (fn, ms) => { let tmo; return (...a) => { clearTimeout(tmo); tmo = setTimeout(() => fn(...a), ms); }; };
const countBy = (map, key) => map.set(key, (map.get(key) || 0) + 1);

/* ------------------------------------------------------------------ numbers */
const loc = () => (S.lang === 'bg' ? 'bg-BG' : 'en-GB');
const conv = eur => (S.cur === 'BGN' ? eur * BGN_PER_EUR : eur);
const unconv = v => (S.cur === 'BGN' ? v / BGN_PER_EUR : v);
const curSym = () => (S.cur === 'BGN' ? ' лв.' : ' €');
const curShort = () => (S.cur === 'BGN' ? 'лв.' : '€');
function fmtInt(v) { return new Intl.NumberFormat(loc(), { maximumFractionDigits: 0 }).format(Math.round(v)); }
function fmtCompact(v) { return new Intl.NumberFormat(loc(), { notation: 'compact', maximumFractionDigits: Math.abs(v) >= 1e4 && Math.abs(v) < 1e5 ? 0 : 1 }).format(v); }
function fmtMetric(key, eurOrCount, compact = false) {
  if (eurOrCount == null) return '–';
  const kind = METRIC_KIND[key] || 'money';
  if (kind === 'count') return fmtInt(eurOrCount);
  if (kind === 'area') return fmtInt(eurOrCount) + ' ' + t('unit_area');
  const v = conv(eurOrCount);
  return (compact ? fmtCompact(v) : fmtInt(v)) + curSym();
}
const fmtSigned = (key, v) => (v == null ? '–' : (v > 0 ? '+' : v < 0 ? '−' : '') + fmtMetric(key, Math.abs(v)));
const metricLabel = k => METRIC_LABEL[S.lang][k] || k;
const shortLabel = k => SHORT_LABEL[S.lang][k] || metricLabel(k);
function median(sorted) { const n = sorted.length; return n ? (sorted[n >> 1] + sorted[(n - 1) >> 1]) / 2 : null; }
function stat(vals, how) {
  if (!vals.length) return null;
  if (how === 'mean') return vals.reduce((a, b) => a + b, 0) / vals.length;
  if (how === 'max') return vals.reduce((a, b) => (b > a ? b : a), -Infinity);
  return median(vals.slice().sort((a, b) => a - b));
}

/* ------------------------------------------------------------------ tooltip */
const tipEl = () => $('#tip');
function showTip(x, y, nodes) {
  const tip = tipEl();
  tip.replaceChildren(...nodes);
  tip.classList.remove('hidden');
  const r = tip.getBoundingClientRect();
  let left = x + 14, top = y + 14;
  if (left + r.width > innerWidth - 8) left = x - r.width - 14;
  if (top + r.height > innerHeight - 8) top = y - r.height - 14;
  tip.style.left = Math.max(8, left) + 'px';
  tip.style.top = Math.max(8, top) + 'px';
}
function hideTip() { tipEl().classList.add('hidden'); }
function tipHandlers(build) {
  return {
    onpointermove: e => showTip(e.clientX, e.clientY, build()),
    onpointerleave: hideTip,
    onfocus: e => { const r = e.currentTarget.getBoundingClientRect(); showTip(r.right, r.top, build()); },
    onblur: hideTip,
  };
}

/* ------------------------------------------------------------------ data */
async function loadMeta() {
  [S.meta, S.strings] = await Promise.all([getJSON('data/meta.json'), getJSON('data/strings.json')]);
}
async function loadYear(y) {
  if (S.years[y]) return S.years[y];
  const d = await getJSON(`data/rank/${y}.json`);
  const C = Object.fromEntries(d.cols.map((c, i) => [c, i]));
  for (const r of d.rows) r.search = norm(`${r[C.name]} ${str(r[C.inst])} ${str(r[C.pos])}`);
  return (S.years[y] = { C, rows: d.rows });
}
/* Annual declarations only, or one declaration per person (annual first, then exit, entry...). */
function baseRows(data, type) {
  const key = 'base_' + type;
  if (data[key]) return data[key];
  const { C } = data;
  let rows;
  if (type === 'a') rows = data.rows.filter(r => r[C.type] === 0);
  else {
    const best = new Map();
    for (const r of data.rows) { const b = best.get(r[C.pid]); if (!b || r[C.type] < b[C.type]) best.set(r[C.pid], r); }
    rows = [...best.values()];
  }
  return (data[key] = rows);
}
async function loadPeople() {
  if (S.people) return S.people;
  const d = await getJSON('data/people.json');
  for (const r of d.rows) r.key = norm(r[1]);
  return (S.people = d.rows);
}
// Annual declarations for a year are due by 15 May of the next, and the register lists them by the end of June.
// Until then the year holds mostly declarations on taking or leaving office.
function yearOpen(y) {
  const b = String(S.meta.built || '');
  const by = +b.slice(0, 4), bm = +b.slice(5, 7);
  return y >= by || (y === by - 1 && bm < 7);
}
const allYears = () => S.meta.years.map(y => y.year).sort((a, b) => b - a);
const yearLabel = y => (yearOpen(y) ? `${y} ${t('year_open')}` : String(y));
function defaultYear() {
  const ys = allYears();
  const closed = ys.filter(y => !yearOpen(y));
  return Math.max(...(closed.length ? closed : ys));
}

/* ------------------------------------------------------------------ router */
function parseHash() {
  const raw = location.hash.slice(1) || '/';
  const [path, qs] = raw.split('?');
  return { path, params: new URLSearchParams(qs || '') };
}
async function route() {
  hideTip();
  const { path, params } = parseHash();
  const section = path.startsWith('/p/') ? 'person' : ['/about', '/regions', '/outliers'].includes(path) ? path.slice(1) : 'rank';
  if (section !== 'person') S.back = location.hash || '#/';
  document.querySelectorAll('nav.main a').forEach(a => a.classList.toggle('active', a.dataset.nav === section));
  if (section !== 'person') document.title = t('brand');
  try {
    if (section === 'person') await renderPerson(path.slice(3), params);
    else if (section === 'about') renderAbout();
    else if (section === 'regions') await renderRegions(params);
    else if (section === 'outliers') await renderOutliers(params);
    else await renderRank(params);
  } catch (e) {
    console.error(e);
    $('#app').replaceChildren(h('p', { class: 'note', text: `${t('error')}: ${e.message}` }));
  }
}

/* ------------------------------------------------------------------ shared controls */
function field(label, ...controls) {
  return h('div', { class: 'fld' }, label instanceof Node ? label : h('div', { class: 'lbl', text: label }), ...controls);
}
function mkSelect(onchange, attrs) {
  const el = h('select', attrs);
  el.addEventListener('change', () => onchange(el.value));
  return el;
}
function fillSelect(sel, options, value) {
  sel.replaceChildren(...options.map(([v, label]) => h('option', { value: v }, label)));
  sel.value = String(value);
}
/* A radio list; options are [value, label, count]. */
function fillRadios(box, name, options, value, onchange) {
  box.replaceChildren(...options.map(([v, label, n]) => {
    const on = String(v) === String(value);
    return h('label', { class: `opt${on ? ' on' : ''}` },
      h('input', { type: 'radio', name, value: v, checked: on, onchange: () => onchange(v) }),
      h('span', { class: 'ol', text: label }), n != null ? h('span', { class: 'cnt', text: fmtInt(n) }) : null);
  }));
}
const withCount = (label, n) => (n == null ? label : `${label} (${fmtInt(n)})`);
function sideHead(onReset) {
  return h('div', { class: 'side-head' }, h('h3', { text: t('filters') }),
    onReset ? h('button', { class: 'linkbtn', onclick: onReset, text: t('reset') }) : null);
}
function sortTh(label, key, cur, dir, onSort, cls, title) {
  const on = cur === key;
  return h('th', {
    class: `sortable ${cls || ''}${on ? ' sorted' : ''}`, tabindex: 0, scope: 'col', title,
    'aria-sort': on ? (dir === 'asc' ? 'ascending' : 'descending') : null,
    onclick: () => onSort(key),
    onkeydown: e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSort(key); } },
  }, label, on ? (dir === 'asc' ? ' ▲' : ' ▼') : '');
}
function pager(total, pg, n, go) {
  const pages = Math.max(1, Math.ceil(total / n));
  const start = (pg - 1) * n;
  return h('div', { class: 'pager' },
    h('span', { class: 'info muted small', text: total ? t('page_of', start + 1, Math.min(start + n, total), fmtInt(total)) : t('no_results') }),
    pages > 1 ? [
      h('button', { class: 'btn', disabled: pg <= 1, onclick: () => go(1), title: t('first'), text: '«' }),
      h('button', { class: 'btn', disabled: pg <= 1, onclick: () => go(pg - 1), text: t('prev') }),
      h('span', { class: 'small muted', text: `${pg} / ${pages}` }),
      h('button', { class: 'btn', disabled: pg >= pages, onclick: () => go(pg + 1), text: t('next') }),
      h('button', { class: 'btn', disabled: pg >= pages, onclick: () => go(pages), title: t('last'), text: '»' }),
    ] : null);
}
function facts(items) {
  return h('dl', { class: 'facts' }, items.filter(Boolean).map(([k, v, extra]) =>
    h('div', null, h('dt', { text: k }), h('dd', null, v, extra ? h('small', { text: extra }) : null))));
}
/* A thin bar under a number, scaled to the largest value in the column. */
function barCell(text, v, max, extra) {
  const pct = max > 0 && v > 0 ? Math.min(1, v / max) : 0;
  return h('td', { class: `num key bar ${extra || ''}` }, text,
    h('span', { class: 'b', style: `width:calc((100% - 16px) * ${pct.toFixed(4)})` }));
}
const groupLabel = g => (g === 'pol' ? t('g_pol') : g === 'all' ? t('g_all') : GROUP_LABEL[S.lang][g] || g);
const inGroup = (g, grp) => g === 'all' || (g === 'pol' ? POLITICAL.includes(grp) : grp === g);
function roleOptions(counts, allLabel) {
  const total = [...counts.values()].reduce((a, b) => a + b, 0);
  const roles = [...counts.entries()].filter(([r, n]) => r && n)
    .sort(([a], [b]) => (a === 'other') - (b === 'other') || roleLabel(a).localeCompare(roleLabel(b), S.lang));
  return [['', withCount(allLabel, total)], ...roles.map(([r, n]) => [r, withCount(roleLabel(r), n)])];
}
function provinceOptions(counts) {
  const total = [...counts.values()].reduce((a, b) => a + b, 0);
  const ps = [...counts.entries()].filter(([p, n]) => p && n).sort(([a], [b]) => provName(a).localeCompare(provName(b), S.lang));
  return [['', withCount(t('all_regions'), total)], ...ps.map(([p, n]) => [p, withCount(provName(p), n)])];
}
function muniOptions(counts) {
  const total = [...counts.values()].reduce((a, b) => a + b, 0);
  const ms = [...counts.entries()].filter(([m, n]) => m && n).sort(([a], [b]) => muniName(a).localeCompare(muniName(b), S.lang));
  return [['', withCount(t('all_munis'), total)], ...ms.map(([m, n]) => [m, withCount(muniName(m), n)])];
}
function downloadCSV(name, header, lines) {
  const esc = v => { const x = String(v ?? ''); return /[",\n;]/.test(x) ? `"${x.replace(/"/g, '""')}"` : x; };
  const text = [header, ...lines].map(l => l.map(esc).join(',')).join('\n');
  const a = h('a', { href: URL.createObjectURL(new Blob(['﻿' + text], { type: 'text/csv;charset=utf-8' })), download: name });
  document.body.append(a); a.click(); a.remove();
}

/* ------------------------------------------------------------------ rankings */
function rankState(p) {
  const m = RANK_METRICS.includes(p.get('m')) ? p.get('m') : 'inc';
  const cols = (p.get('cols') || localStorage.getItem('cols') || '').split(',').filter(k => RANK_METRICS.includes(k));
  return {
    y: +p.get('y') || defaultYear(),
    g: p.get('g') && (p.get('g') === 'pol' || p.get('g') === 'all' || GROUPS.includes(p.get('g'))) ? p.get('g') : 'pol',
    t: p.get('t') === 'any' ? 'any' : 'a',
    m,
    s: ['name', 'delta', ...RANK_METRICS].includes(p.get('s')) ? p.get('s') : m,
    d: p.get('d') === 'asc' ? 'asc' : 'desc',
    q: p.get('q') || '',
    ro: p.get('ro') || '',
    r: p.get('r') || '',
    c: +p.get('c') || 0,
    min: p.get('min') !== null && p.get('min') !== '' && isFinite(+p.get('min')) ? +p.get('min') : null,
    cols: cols.length ? cols : DEFAULT_COLS.slice(),
    n: PAGE_SIZES.includes(+p.get('n')) ? +p.get('n') : 50,
    pg: Math.max(1, +p.get('pg') || 1),
  };
}
function rankHash(f) {
  const p = new URLSearchParams();
  p.set('y', f.y); p.set('g', f.g); p.set('t', f.t); p.set('m', f.m);
  if (f.ro) p.set('ro', f.ro);
  if (f.r) p.set('r', f.r);
  if (f.q) p.set('q', f.q);
  if (f.c) p.set('c', f.c);
  if (f.min != null) p.set('min', f.min);
  if (f.s !== f.m) p.set('s', f.s);
  if (f.d !== 'desc') p.set('d', f.d);
  if (f.cols.join(',') !== DEFAULT_COLS.join(',')) p.set('cols', f.cols.join(','));
  if (f.n !== 50) p.set('n', f.n);
  if (f.pg > 1) p.set('pg', f.pg);
  return '#/rank?' + p.toString();
}
function rankTests(C, f) {
  return {
    g: r => inGroup(f.g, r[C.group]),
    ro: r => !f.ro || r[C.role] === f.ro,
    r: r => !f.r || (f.r.length === 3 ? provOf(r[C.loc]) === f.r : r[C.loc] === f.r),
  };
}
/* Counts for each filter under all the other filters, so that a list only offers what has entries. */
function rankFacets(base, C, f) {
  const T = rankTests(C, f);
  const fp = f.r ? provOf(f.r) : null;
  const group = new Map(), role = new Map(), prov = new Map(), muni = new Map();
  for (const r of base) {
    const g = T.g(r), ro = T.ro(r), rg = T.r(r);
    if (ro && rg) countBy(group, r[C.group]);
    if (g && rg) countBy(role, r[C.role]);
    if (g && ro) {
      const p = provOf(r[C.loc]);
      if (p) countBy(prov, p);
      if (fp && p === fp && muniOf(r[C.loc])) countBy(muni, r[C.loc]);
    }
  }
  return { group, role, prov, muni };
}

async function renderRank(params) {
  const app = $('#app');
  const f = rankState(params);
  const years = allYears();
  if (!years.includes(f.y)) f.y = defaultYear();
  if (!years.includes(f.c) || f.c === f.y) f.c = 0;
  let colsOpen = false;

  const ySel = mkSelect(v => update({ y: +v, c: +v === f.c ? 0 : f.c }));
  const tBox = h('div', { class: 'opts' }), gBox = h('div', { class: 'opts' });
  const roSel = mkSelect(v => update({ ro: v }));
  const pSel = mkSelect(v => update({ r: v }));
  const mSel = mkSelect(v => update({ r: v || provOf(f.r) || '' }));
  const mFld = field(t('f_muni'), mSel);
  const qIn = h('input', { type: 'search', value: f.q, placeholder: '…' });
  qIn.addEventListener('input', debounce(() => update({ q: qIn.value.trim() }), 250));
  const minLbl = h('div', { class: 'lbl' });
  const minIn = h('input', { type: 'number', min: 0, step: 'any', inputmode: 'numeric' });
  const minShown = () => (f.min == null ? '' : String(Math.round(METRIC_KIND[f.m] === 'money' ? conv(f.min) : f.min)));
  minIn.value = minShown();
  minIn.addEventListener('input', debounce(() => {
    const v = minIn.value.trim();
    update({ min: v === '' || !isFinite(+v) ? null : (METRIC_KIND[f.m] === 'money' ? unconv(+v) : +v) });
  }, 350));
  const aside = h('aside', { class: 'side' },
    sideHead(() => { location.hash = `#/rank?y=${f.y}&m=${f.m}`; }),
    field(t('f_year'), ySel), field(t('f_type'), tBox), field(t('f_group'), gBox),
    field(t('f_role'), roSel), field(t('f_prov'), pSel), mFld,
    field(t('f_text'), qIn), field(minLbl, minIn));
  const main = h('section', { class: 'content' }, h('p', { class: 'muted', text: t('loading') }));
  app.replaceChildren(h('div', { class: 'page' }, aside, main));

  async function update(change, keepPage) {
    Object.assign(f, change);
    if ('m' in change) { f.s = f.m; f.d = 'desc'; f.min = null; minIn.value = ''; }
    if (!keepPage && !('pg' in change)) f.pg = 1;
    await draw();
  }
  const goPage = async p => { await update({ pg: p }); scrollTo(0, 0); };
  const sortBy = key => update({ s: key, d: f.s === key && f.d === 'desc' ? 'asc' : (key === 'name' ? 'asc' : 'desc') });

  async function draw() {
    main.classList.add('loading');
    const [data, prevData] = await Promise.all([loadYear(f.y), f.c ? loadYear(f.c) : null]);
    main.classList.remove('loading');
    const { C } = data;
    const base = baseRows(data, f.t);

    // Lists only offer what has entries under the other filters. A role or place left without entries by a
    // change elsewhere is dropped (the text filter and the minimum only narrow the results, not the lists).
    let fac;
    for (let i = 0; i < 4; i++) {
      fac = rankFacets(base, C, f);
      if (f.ro && !fac.role.get(f.ro)) { f.ro = ''; continue; }
      if (f.r && f.r.length > 3 && !fac.muni.get(f.r)) { f.r = provOf(f.r) || ''; continue; }
      if (f.r && f.r.length === 3 && !fac.prov.get(f.r)) { f.r = ''; continue; }
      break;
    }
    history.replaceState(null, '', rankHash(f));

    // ---- filters
    fillSelect(ySel, years.map(y => [y, yearLabel(y)]), f.y);
    fillRadios(tBox, 'rt', [['a', t('t_a')], ['any', t('t_any')]], f.t, v => update({ t: v }));
    const gAll = [...fac.group.values()].reduce((a, b) => a + b, 0);
    const gPol = POLITICAL.reduce((a, g) => a + (fac.group.get(g) || 0), 0);
    fillRadios(gBox, 'rg', [['pol', t('g_pol'), gPol],
      ...GROUPS.filter(g => fac.group.get(g) || g === f.g).map(g => [g, groupLabel(g), fac.group.get(g) || 0]),
      ['all', t('g_all'), gAll]], f.g, v => update({ g: v }));
    fillSelect(roSel, roleOptions(fac.role, t('all_roles')), f.ro);
    fillSelect(pSel, provinceOptions(fac.prov), provOf(f.r) || '');
    mFld.classList.toggle('hidden', !f.r || !fac.muni.size);
    if (f.r) fillSelect(mSel, muniOptions(fac.muni), f.r.length > 3 ? f.r : '');
    minLbl.textContent = `${t('f_min')}: ${shortLabel(f.m).replace('*', '')}${METRIC_KIND[f.m] === 'money' ? ', ' + curShort() : ''}`;

    // ---- results
    const T = rankTests(C, f);
    const terms = f.q ? norm(f.q).split(' ').filter(Boolean) : null;
    const mi = C[f.m];
    const rows = base.filter(r => T.g(r) && T.ro(r) && T.r(r) && (!terms || terms.every(q => r.search.includes(q)))
      && (f.min == null || r[mi] >= f.min - 0.5));
    let delta = null;
    if (prevData) {
      const PC = prevData.C;
      const prev = new Map(baseRows(prevData, f.t).map(r => [r[PC.pid], r]));
      delta = new Map();
      for (const r of rows) { const p = prev.get(r[C.pid]); if (p) delta.set(r, r[mi] - p[PC[f.m]]); }
    } else if (f.s === 'delta') f.s = f.m;
    const val = (r, k) => (k === 'delta' ? (delta.has(r) ? delta.get(r) : null) : r[C[k]]);
    const sign = f.d === 'asc' ? 1 : -1;
    const sorted = f.s === 'name'
      ? rows.slice().sort((a, b) => sign * a[C.name].localeCompare(b[C.name], 'bg'))
      : rows.slice().sort((a, b) => {
        const va = val(a, f.s), vb = val(b, f.s);
        if (va == null || vb == null) return (va == null) - (vb == null);
        return sign * (va - vb) || a[C.name].localeCompare(b[C.name], 'bg');
      });
    const vals = rows.map(r => r[mi]).sort((a, b) => a - b);
    let top = null;
    for (const r of rows) if (!top || r[mi] > top[mi]) top = r;

    const out = [];
    const who = [groupLabel(f.g), roleLabel(f.ro), f.r ? regionName(f.r) : '', f.q ? `„${f.q}“` : ''].filter(Boolean);
    out.push(h('h1', { text: `${metricLabel(f.m)} — ${f.y}` }));
    out.push(h('p', { class: 'sub' }, who.join(' · '), '. ', h('span', { class: 'small', text: t('household') })));
    if (yearOpen(f.y)) out.push(h('p', { class: 'note', text: t('year_incomplete', f.y) }));
    if ((f.m === 'sal' || f.cols.includes('sal')) && f.y < 2018) out.push(h('p', { class: 'note', text: t('sal_pre2018') }));
    out.push(facts([
      [t('n_decl'), fmtInt(rows.length)],
      [t('st_median'), fmtMetric(f.m, median(vals))],
      [t('st_mean'), fmtMetric(f.m, stat(vals, 'mean'))],
      [t('st_top'), fmtMetric(f.m, top ? top[mi] : null), top ? top[C.name] : ''],
      delta && delta.size ? [`${t('st_median')}: ${t('col_delta', f.c).toLowerCase()}`, fmtSigned(f.m, median([...delta.values()].sort((a, b) => a - b))), `n=${fmtInt(delta.size)}`] : null,
    ]));

    // ---- toolbar
    const colsMenu = h('details', { class: 'menu', open: colsOpen, ontoggle: e => { colsOpen = e.currentTarget.open; } },
      h('summary', { class: 'btn', text: `${t('cols')} (${new Set([f.m, ...f.cols]).size})` }),
      h('div', { class: 'pop' }, RANK_METRICS.map(k => h('label', null,
        h('input', {
          type: 'checkbox', checked: k === f.m || f.cols.includes(k), disabled: k === f.m,
          onchange: e => {
            const cols = e.target.checked ? RANK_METRICS.filter(x => x === k || f.cols.includes(x)) : f.cols.filter(x => x !== k);
            localStorage.setItem('cols', cols.join(','));
            update({ cols }, true);
          },
        }), metricLabel(k)))));
    out.push(h('div', { class: 'toolbar' },
      h('label', null, t('f_metric'), mkSelectWith(RANK_METRICS.map(k => [k, metricLabel(k)]), f.m, v => update({ m: v }))),
      h('label', null, t('cmp_with'), mkSelectWith([[0, t('no_cmp')], ...years.filter(y => y !== f.y).map(y => [y, y])], f.c,
        v => update({ c: +v, s: +v ? f.s : (f.s === 'delta' ? f.m : f.s) }))),
      colsMenu,
      h('span', { class: 'grow' }),
      h('label', null, t('per_page'), mkSelectWith(PAGE_SIZES.map(n => [n, n]), f.n, v => update({ n: +v }))),
      h('button', { class: 'btn', title: 'CSV', onclick: () => rankCSV(sorted, C, f, delta), text: `↓ ${t('csv')}` })));

    // ---- table
    const cols = [f.m, ...(delta ? ['delta'] : []), ...RANK_METRICS.filter(k => k !== f.m && f.cols.includes(k))];
    const start = (f.pg - 1) * f.n;
    if (start >= sorted.length && f.pg > 1) { f.pg = 1; return draw(); }
    const pageRows = sorted.slice(start, start + f.n);
    const max = vals.length ? vals[vals.length - 1] : 0;
    const table = h('table', { class: 'data' },
      h('thead', null, h('tr', null,
        h('th', { class: 'num', text: t('col_rank') }),
        sortTh(t('col_name'), 'name', f.s, f.d, sortBy),
        h('th', { text: t('col_place') }),
        cols.map(k => sortTh(k === 'delta' ? t('col_delta', f.c) : shortLabel(k), k, f.s, f.d, sortBy, 'num',
          k === 'delta' ? `${metricLabel(f.m)}: ${t('col_delta', f.c)}` : metricLabel(k))))),
      h('tbody', null, pageRows.map((r, i) => h('tr', null,
        h('td', { class: 'num rank', text: start + i + 1 }),
        h('td', { class: 'who' },
          h('a', { href: `#/p/${r[C.pid]}`, text: r[C.name] }),
          r[C.type] !== 0 ? h('span', { class: 'tag', text: TYPE_LABEL[S.lang][TYPE_KEYS[r[C.type]]] }) : null,
          r[C.chk] ? h('span', { class: 'tag warn', text: t('chk') }) : null,
          h('div', { class: 'pos', text: [str(r[C.pos]), str(r[C.inst])].filter(Boolean).join(' — ') })),
        h('td', { class: 'pos place', text: placeName(r[C.loc]) }),
        cols.map(k => (k === f.m ? barCell(fmtMetric(k, r[C[k]]), r[C[k]], max)
          : k === 'delta' ? h('td', { class: 'num', text: fmtSigned(f.m, val(r, 'delta')) })
            : h('td', { class: 'num', text: fmtMetric(k, r[C[k]]) })))))));
    out.push(h('div', { class: 'table-wrap' }, table), pager(sorted.length, f.pg, f.n, goPage));
    main.replaceChildren(...out);
  }
  await draw();
}
function mkSelectWith(options, value, onchange) {
  const el = mkSelect(onchange);
  fillSelect(el, options, value);
  return el;
}
function rankCSV(rows, C, f, delta) {
  const keys = RANK_METRICS;
  const money = k => METRIC_KIND[k] === 'money';
  const header = ['name', 'position', 'institution', 'group', 'role', 'place', 'type', 'year',
    ...keys.map(k => k + (money(k) ? '_' + S.cur : '')), ...(delta ? [`${f.m}_change_since_${f.c}`] : []), 'source'];
  const lines = rows.map(r => [r[C.name], str(r[C.pos]), str(r[C.inst]), r[C.group], r[C.role] || '', placeName(r[C.loc]),
    TYPE_KEYS[r[C.type]], f.y, ...keys.map(k => (money(k) ? Math.round(conv(r[C[k]])) : r[C[k]])),
    ...(delta ? [delta.has(r) ? Math.round(money(f.m) ? conv(delta.get(r)) : delta.get(r)) : ''] : []),
    `${REGISTER}/${r[C.folder]}/${r[C.file]}.xml`]);
  downloadCSV(`declarations-${f.y}-${f.g}-${f.m}.csv`, header, lines);
}

/* ------------------------------------------------------------------ person */
const TYPE_PREF = { annual: 0, exit: 1, exit2: 2, entry: 3, change: 4 };
const dateKey = d => { const m = /(\d{1,2})\.(\d{1,2})\.(\d{4})/.exec(d || ''); return m ? `${m[3]}${m[2].padStart(2, '0')}${m[1].padStart(2, '0')}` : '0'; };

function yearSeries(decls) {
  const best = new Map();
  for (const d of decls) {
    if (!d.m || !Object.keys(d.m).length || !d.y) continue;
    const b = best.get(d.y);
    const score = x => [(TYPE_PREF[x.t] ?? 9), x.chk ? 1 : 0, -dateKey(x.ed)];
    if (!b) { best.set(d.y, d); continue; }
    const [a1, a2, a3] = score(d), [b1, b2, b3] = score(b);
    if (a1 < b1 || (a1 === b1 && (a2 < b2 || (a2 === b2 && a3 < b3)))) best.set(d.y, d);
  }
  return [...best.values()].sort((a, b) => a.y - b.y);
}

async function renderPerson(pid, params) {
  const app = $('#app');
  if (!/^[0-9a-f]{10}$/.test(pid)) { app.replaceChildren(h('p', { text: t('not_found') })); return; }
  const fresh = !S.person || S.person.id !== pid;
  if (fresh) {
    app.replaceChildren(h('p', { class: 'muted', text: t('loading') }));
    try { S.person = { id: pid, doc: await getJSON(`data/p/${pid.slice(0, 2)}/${pid}.json`) }; } catch { app.replaceChildren(h('p', { text: t('not_found') })); return; }
  }
  const doc = S.person.doc;
  document.title = `${doc.name} — ${t('brand')}`;
  const decls = doc.decls;
  const series = yearSeries(decls);
  const tabs = ['sum', 'decl', ...(series.length > 1 ? ['cmp'] : [])];
  const tab = tabs.includes(params.get('tab')) ? params.get('tab') : (series.length ? 'sum' : 'decl');
  const openId = params.get('d') || '';
  const lp = decls[0].pos[0];

  // positions held, with the years of the declarations that name them
  const positions = new Map();
  for (const d of decls) for (const p of d.pos) {
    const key = `${p[3]}|${p[2] || p[1]}`;
    const e = positions.get(key) || positions.set(key, { p, lo: d.y, hi: d.y }).get(key);
    if (d.y) { e.lo = Math.min(e.lo || d.y, d.y); e.hi = Math.max(e.hi || d.y, d.y); }
  }
  const posList = [...positions.values()].sort((a, b) => (b.hi || 0) - (a.hi || 0));

  const out = [];
  out.push(h('div', { class: 'crumbs' }, h('a', { href: S.back || '#/' }, '← ', t('back'))));
  out.push(h('h1', { text: doc.name }));
  out.push(h('p', { class: 'person-role' }, [lp[3], lp[2] || lp[1]].filter(Boolean).join(' — '),
    h('span', { class: 'tag', text: GROUP_LABEL[S.lang][doc.group] || doc.group })));
  if (doc.aliases.length) out.push(h('p', { class: 'muted small', text: `${t('p_aliases')}: ${doc.aliases.join(', ')}` }));
  if (posList.length > 1) {
    out.push(h('ul', { class: 'positions' }, posList.slice(0, 12).map(x => h('li', null,
      h('b', { text: x.lo && x.hi && x.lo !== x.hi ? `${x.lo}–${x.hi}` : String(x.hi || x.lo || '?') }),
      [x.p[3], x.p[2] || x.p[1]].filter(Boolean).join(' — ')))));
  }
  const tabLabel = { sum: t('tab_sum'), decl: `${t('tab_decl')} (${decls.length})`, cmp: t('tab_cmp') };
  out.push(h('nav', { class: 'tabs' }, tabs.map(k => h('a', {
    href: `#/p/${pid}${k === 'sum' ? '' : '?tab=' + k}`, class: k === tab ? 'active' : null, text: tabLabel[k],
  }))));
  const body = h('div');
  out.push(body);
  app.replaceChildren(...out);

  if (tab === 'sum') body.append(...personYears(pid, series));
  else if (tab === 'cmp') body.append(comparePanel(series));
  else body.append(...personDecls(decls, openId));
  if (openId) { const el = document.getElementById('d-' + openId); if (el) el.scrollIntoView({ block: 'start' }); }
  else if (fresh) scrollTo(0, 0);
}

function personYears(pid, series) {
  if (!series.length) return [h('p', { class: 'muted', text: t('p_none') })];
  let key = YEAR_COLS.includes(sessionStorage.getItem('pchart')) ? sessionStorage.getItem('pchart') : 'inc';
  const chartBox = h('div', { class: 'chart' });
  const tableBox = h('div', { class: 'table-wrap' });
  const sel = mkSelectWith(YEAR_COLS.map(k => [k, metricLabel(k)]), key, v => pickKey(v));
  function pickKey(k) { key = k; sessionStorage.setItem('pchart', k); sel.value = k; draw(); }
  function draw() {
    chartBox.replaceChildren(series.length > 1 ? columnChart(series.map(d => ({ x: d.y, v: d.m[key] || 0, d })), key) : '');
    tableBox.replaceChildren(h('table', { class: 'data' },
      h('thead', null, h('tr', null, h('th', { text: t('col_year') }), h('th', { text: t('col_type') }),
        YEAR_COLS.map(k => h('th', {
          class: `num chartable${k === key ? ' charted' : ''}`, title: metricLabel(k), tabindex: 0,
          onclick: () => pickKey(k), onkeydown: e => { if (e.key === 'Enter') pickKey(k); },
        }, shortLabel(k))))),
      h('tbody', null, series.slice().reverse().map(d => h('tr', null,
        h('td', null, h('a', { href: `#/p/${pid}?tab=decl&d=${d.id}`, text: d.y })),
        h('td', { class: 'muted', text: TYPE_LABEL[S.lang][d.t] || d.t }),
        YEAR_COLS.map(k => h('td', { class: `num${k === key ? ' charted' : ''}`, text: fmtMetric(k, d.m[k]) })))))));
  }
  draw();
  return [
    series.length > 1 ? h('div', { class: 'toolbar' }, h('label', null, t('chart'), sel)) : null,
    chartBox, tableBox,
    h('p', { class: 'muted small', text: series.length > 1 ? t('p_chart_hint') : '' }),
  ].filter(Boolean);
}

function personDecls(decls, openId) {
  const list = h('div');
  const draw = () => list.replaceChildren(...decls.map((d, i) => declCard(d, openId ? d.id === openId : i === 0)));
  const box = h('input', { type: 'checkbox', checked: S.raw, onchange: e => { S.raw = e.target.checked; localStorage.setItem('raw', S.raw ? '1' : '0'); draw(); } });
  draw();
  return [
    h('div', { class: 'toolbar' }, h('label', { class: 'check' }, box, t('as_declared'))),
    h('p', { class: 'muted small' }, t('money_note'), ' ', t('p_same_name')),
    list,
  ];
}

function declCard(d, open) {
  const p = d.pos[0];
  const summary = h('summary', null,
    h('span', { class: 'when', text: `${d.y || '?'} · ${TYPE_LABEL[S.lang][d.t] || d.tr || d.t || '—'}` }),
    h('span', { class: 'where', text: [p[3], p[2] || p[1]].filter(Boolean).join(' — ') }),
    h('span', { class: 'muted small', text: `${t('filed')} ${d.ed || d.dd || '?'}` }),
    d.corr ? h('span', { class: 'tag', text: t('corr') }) : null,
    d.chk ? h('span', { class: 'tag warn', text: t('chk') }) : null,
    d.cur === 'EUR' ? h('span', { class: 'tag', text: t('eur_form') }) : null,
    h('a', { class: 'small', href: `${REGISTER}/${d.f[0]}/${d.id}.xml`, target: '_blank', rel: 'noopener', text: t('original'), onclick: e => e.stopPropagation() }),
  );
  const body = h('div', { class: 'body' });
  const det = h('details', { class: 'decl', id: 'd-' + d.id, open }, summary, body);
  const fill = () => {
    if (body.childElementCount) return;
    if (d.m && Object.keys(d.m).length) {
      body.append(h('div', { class: 'decl-kpis' },
        ['inc', 'bank', 'cash', 'funds', 'debt', 're_n', 'veh_n', 'net'].map(k => h('span', null, `${shortLabel(k)}: `, h('b', { text: fmtMetric(k, d.m[k]) }))),
      ));
    }
    if (d.warn && d.warn.length) body.append(...warnNotes(d.warn));
    if (d.bad) body.append(h('p', { class: 'note', text: t('form_failed') }));
    for (const [si, rows, eur] of d.tb) body.append(declTable(S.meta.schemas[si], rows, eur, d));
  };
  if (open) fill(); else det.addEventListener('toggle', fill, { once: true });
  return det;
}

function trHeader(hd) {
  if (S.lang === 'bg') return hd;
  const [a, b] = hd.includes(': ') ? hd.split(': ') : [null, hd];
  const find = (list, x) => (list.find(([bg]) => x.includes(bg)) || [])[1];
  const tb = find(HDR_EN, b) || b;
  const ta = a ? (find(PARENT_EN, a) || a) : null;
  return ta ? `${ta}: ${tb}` : tb;
}
function trIncome(label) {
  if (S.lang === 'bg') return label;
  return (INCOME_EN.find(([bg]) => label.includes(bg)) || [])[1] || label;
}
// "Цена на придобиване /лв./", "Равностойност в лв." -> without the currency
const stripCur = c => c.replace(/\s*\/\s*(лв\.?|лева|евро)\s*\/\s*$/i, '').replace(/\s+в\s+(лв\.?|лева|евро(?:евро)?)\.?\s*$/i, '');
const colCur = (c, formCur) => (/евро/i.test(c) ? '€' : /лв|лева/i.test(c) ? 'лв.' : formCur === 'EUR' ? '€' : 'лв.');

/* One table of a declaration. Money cells show the euro value the totals use (or leva, with the лв. switch);
 * the text as typed is in the tooltip, or shown instead with "amounts as declared". */
function declTable(schema, rows, eur, d) {
  const kind = schema.kind;
  const money = new Map((eur || []).map(([ci, vals]) => [ci, vals]));
  const conv1 = !S.raw;
  return h('div', { class: 'dtable' },
    h('h4', null, KIND_LABEL[S.lang][kind] || schema.desc, ' ', h('small', { text: schema.desc.length > 140 ? schema.desc.slice(0, 140) + '…' : schema.desc })),
    h('div', { class: 'table-wrap' }, h('table', { class: 'data' },
      h('thead', null, h('tr', null, schema.cols.map((c, i) => (money.has(i)
        ? h('th', { class: 'num', title: c, text: conv1 ? `${trHeader(stripCur(c))}, ${curShort()}` : trHeader(c) })
        : h('th', { text: trHeader(c) }))))),
      h('tbody', null, rows.map((r, ri) => h('tr', null, r.map((v, i) => {
        if (kind === 'income' && i === 0) return h('td', { text: trIncome(v) });
        const vals = money.get(i);
        if (!vals) return h('td', { text: v });
        if (!conv1) return h('td', { class: 'num', text: v });
        const e = vals[ri];
        if (e == null) return h('td', { class: 'num unread', title: v ? t('cell_unread') : null, text: v });
        return h('td', {
          class: `num${v ? '' : ' computed'}`,
          title: v ? t('cell_declared', `${v} ${colCur(schema.cols[i], d.cur)}`) : t('cell_computed'),
          text: fmtInt(conv(e)) + curSym(),
        });
      })))))));
}

/* A column chart of one measure across years (one series: no legend; the select above names it). */
function niceTicks(lo, hi, n = 4) {
  if (hi === lo) hi = lo + 1;
  const raw = (hi - lo) / n, mag = 10 ** Math.floor(Math.log10(raw)), f = raw / mag;
  const step = (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * mag;
  const out = [];
  for (let v = Math.floor(lo / step) * step; v <= hi + step * 0.001; v += step) out.push(v);
  if (out[out.length - 1] < hi) out.push(out[out.length - 1] + step);
  return out;
}
function columnChart(points, key) {
  const W = 760, H = 210, L = 56, R = 8, T = 20, B = 22;
  const money = METRIC_KIND[key] === 'money';
  const vals = points.map(p => (money ? conv(p.v) : p.v));
  const ticks = niceTicks(Math.min(0, ...vals), Math.max(0, ...vals));
  const lo = ticks[0], hi = ticks[ticks.length - 1];
  const y = v => T + (H - T - B) * (1 - (v - lo) / (hi - lo));
  const band = (W - L - R) / points.length;
  const bw = Math.min(34, band * 0.6);
  const y0 = y(0);
  const g = [];
  for (const tv of ticks) {
    g.push(s('line', { class: tv === 0 ? 'baseline' : 'gridline', x1: L, x2: W - R, y1: y(tv), y2: y(tv) }));
    g.push(s('text', { x: L - 6, y: y(tv) + 4, 'text-anchor': 'end', text: fmtCompact(tv) }));
  }
  const every = Math.ceil(points.length / 14);
  let imax = 0;
  vals.forEach((v, i) => { if (v > vals[imax]) imax = i; });
  points.forEach((p, i) => {
    const v = vals[i], x = L + band * i + (band - bw) / 2, yv = y(v);
    const top = Math.min(yv, y0), bot = Math.max(yv, y0);
    const tipNodes = () => [h('div', { class: 'v', text: fmtMetric(key, p.v) }),
      h('div', { class: 'k', text: `${p.x} · ${TYPE_LABEL[S.lang][p.d.t] || p.d.t}` })];
    g.push(s('g', { tabindex: 0, ...tipHandlers(tipNodes) },
      s('rect', { class: 'hit', x: L + band * i, y: T, width: band, height: H - T - B }),
      s('rect', { class: 'col', x, y: top, width: bw, height: Math.max(v ? 1 : 0, bot - top) })));
    if (i % every === 0 || i === points.length - 1) {
      g.push(s('text', { x: x + bw / 2, y: H - 6, 'text-anchor': 'middle', text: String(p.x) }));
    }
    if (i === points.length - 1 || (i === imax && v > 0)) {
      g.push(s('text', { class: 'lbl', x: x + bw / 2, y: (v >= 0 ? top : bot + 12) - 4, 'text-anchor': 'middle', text: money ? fmtCompact(v) : fmtInt(v) }));
    }
  });
  return s('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': metricLabel(key) }, g);
}

/* ------------------------------------------------------------------ places and roles */
const provOf = loc => (!loc ? null : loc.startsWith('P:') ? loc.slice(2) : loc.slice(0, 3));
const muniOf = loc => (loc && !loc.startsWith('P:') ? loc : null);
const provName = c => (!c ? '' : S.meta.provinces[c] ? S.meta.provinces[c][S.lang === 'bg' ? 0 : 1] : c);
const muniName = c => (S.meta.municipalities[c] ? S.meta.municipalities[c][0] : c);
const roleLabel = r => (r ? ROLE_LABEL[S.lang][r] || r : '');
function placeName(loc) {
  if (!loc) return '';
  const p = provOf(loc), m = muniOf(loc);
  if (!m) return provName(p);
  return muniName(m) === provName(p) || p === 'SOF' ? muniName(m) : `${muniName(m)}, ${provName(p)}`;
}
const regionName = code => (code.length === 3 ? provName(code) : placeName(code));
/* A keyboard-reachable control that is not a link. */
const pick = (attrs, fn) => ({ ...attrs, role: 'button', tabindex: 0, onclick: fn,
  onkeydown: e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fn(); } } });

/* ------------------------------------------------------------------ regions */
const REGION_METRICS = ['sal', 'inc', 'inc_s', 'sav', 'bank', 'debt', 'fin', 'net', 're_n', 'land', 'veh_n'];
const REGION_ROLES = ['mayor', 'deputy_mayor', 'village_mayor', 'district_mayor', 'council_chair', 'councillor', 'chief_architect',
  'governor', 'deputy_governor', 'judge', 'prosecutor', 'investigator', 'school_head', 'kindergarten_head', 'hospital_head',
  'director', 'exec_director', 'manager', 'head', 'board_member', 'secretary', 'chair', 'rector', 'other'];
const STATS = ['median', 'mean', 'max'];

async function loadGeo(level) {
  S.geo = S.geo || {};
  if (!S.geo[level]) S.geo[level] = await getJSON(`data/geo/${level === 'muni' ? 'municipalities' : 'provinces'}.json`);
  return S.geo[level];
}

async function renderRegions(params) {
  const app = $('#app');
  const years = allYears();
  const f = {
    y: years.includes(+params.get('y')) ? +params.get('y') : defaultYear(),
    ro: REGION_ROLES.includes(params.get('ro')) ? params.get('ro') : 'mayor',
    m: REGION_METRICS.includes(params.get('m')) ? params.get('m') : 'sal',
    st: STATS.includes(params.get('st')) ? params.get('st') : 'median',
    lv: params.get('lv') === 'muni' ? 'muni' : 'prov',
    mn: [1, 3, 5, 10].includes(+params.get('mn')) ? +params.get('mn') : 3,
    sel: params.get('sel') || '',
    rs: ['name', 'n', ...STATS].includes(params.get('rs')) ? params.get('rs') : '',
    rd: params.get('rd') === 'asc' ? 'asc' : 'desc',
  };
  const ySel = mkSelect(v => update({ y: +v }));
  const roSel = mkSelect(v => update({ ro: v }));
  const mSel = mkSelectWith(REGION_METRICS.map(k => [k, metricLabel(k)]), f.m, v => update({ m: v }));
  const stBox = h('div', { class: 'opts' }), lvBox = h('div', { class: 'opts' });
  const mnSel = mkSelectWith([1, 3, 5, 10].map(n => [n, n]), f.mn, v => update({ mn: +v }));
  const aside = h('aside', { class: 'side' },
    sideHead(() => { location.hash = '#/regions'; }),
    field(t('f_year'), ySel), field(t('f_role'), roSel), field(t('f_metric'), mSel),
    field(t('f_stat'), stBox), field(t('f_level'), lvBox), field(t('f_minn'), mnSel));
  const main = h('section', { class: 'content' }, h('p', { class: 'muted', text: t('loading') }));
  app.replaceChildren(h('div', { class: 'page' }, aside, main));

  async function update(change, scroll) {
    if ('lv' in change) change.sel = '';
    if ('st' in change) change.rs = '';
    Object.assign(f, change);
    await draw();
    if (scroll) { const el = $('#drill'); if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
  }
  const choose = code => update({ sel: code === f.sel ? '' : code }, code !== f.sel);

  async function draw() {
    main.classList.add('loading');
    const [data, shapes] = await Promise.all([loadYear(f.y), loadGeo(f.lv)]);
    main.classList.remove('loading');
    const { C } = data;
    const annual = data.rows.filter(r => r[C.type] === 0 && r[C.loc]);
    const roleN = new Map();
    for (const r of annual) if (REGION_ROLES.includes(r[C.role])) countBy(roleN, r[C.role]);
    if (!roleN.get(f.ro)) f.ro = roleN.get('mayor') ? 'mayor' : ([...roleN.entries()].sort((a, b) => b[1] - a[1])[0] || [f.ro])[0];
    const p = new URLSearchParams({ y: f.y, ro: f.ro, m: f.m, st: f.st, lv: f.lv });
    if (f.mn !== 3) p.set('mn', f.mn);
    if (f.sel) p.set('sel', f.sel);
    if (f.rs) { p.set('rs', f.rs); p.set('rd', f.rd); }
    history.replaceState(null, '', '#/regions?' + p);

    fillSelect(ySel, years.map(y => [y, yearLabel(y)]), f.y);
    fillSelect(roSel, roleOptions(roleN, t('all_roles')).slice(1), f.ro);
    fillRadios(stBox, 'st', STATS.map(k => [k, t('st_' + k)]), f.st, v => update({ st: v }));
    fillRadios(lvBox, 'lv', [['prov', t('lvl_prov')], ['muni', t('lvl_muni')]], f.lv, v => update({ lv: v }));

    const rows = annual.filter(r => r[C.role] === f.ro);
    const key = r => (f.lv === 'muni' ? muniOf(r[C.loc]) : provOf(r[C.loc]));
    const groups = new Map();
    for (const r of rows) { const k = key(r); if (k) (groups.get(k) || groups.set(k, []).get(k)).push(r); }
    const mi = C[f.m];
    const all = [...groups.entries()].map(([code, rs]) => {
      const vs = rs.map(r => r[mi]);
      const a = { code, n: rs.length, median: stat(vs, 'median'), mean: stat(vs, 'mean'), max: stat(vs, 'max'), rows: rs,
        top: rs.reduce((x, y) => (y[mi] > x[mi] ? y : x)) };
      a.v = a[f.st];
      return a;
    });
    const areas = all.filter(a => a.n >= f.mn);
    const few = all.filter(a => a.n < f.mn);
    const label = code => (f.lv === 'muni' ? placeName(code) : provName(code));
    const stLabel = t('st_' + f.st);
    const out = [h('h1', { text: `${stLabel}: ${metricLabel(f.m)} — ${roleLabel(f.ro)}, ${f.y}` }),
      h('p', { class: 'sub', text: t('regions_lede') })];
    if (f.m === 'sal' && f.y < 2018) out.push(h('p', { class: 'note', text: t('sal_pre2018') }));
    if (!areas.length) {
      out.push(h('p', { class: 'note', text: `${roleLabel(f.ro)}, ${f.y}: ${t('no_data')}` }));
      main.replaceChildren(...out);
      return;
    }
    const byV = areas.slice().sort((a, b) => b.v - a.v);
    const best = byV[0], worst = byV[byV.length - 1];
    out.push(facts([
      [t('st_top'), fmtMetric(f.m, best.v), `${label(best.code)} · n=${best.n}`],
      [S.lang === 'bg' ? 'Най-ниска' : 'Lowest', fmtMetric(f.m, worst.v), `${label(worst.code)} · n=${worst.n}`],
      [`${stLabel}, ${t('all_regions').toLowerCase()}`, fmtMetric(f.m, stat(rows.map(r => r[mi]), f.st))],
      [t('n_decl'), fmtInt(rows.length), `${areas.length} ${(f.lv === 'muni' ? t('lvl_muni') : t('lvl_prov')).toLowerCase()}`],
    ]));

    // region table, sortable
    const rs = f.rs || f.st, sign = f.rd === 'asc' ? 1 : -1;
    const sortedAreas = areas.slice().sort((a, b) => (rs === 'name'
      ? sign * label(a.code).localeCompare(label(b.code), S.lang) : sign * (a[rs] - b[rs]) || b.n - a.n));
    const sortR = k => update({ rs: k, rd: (f.rs || f.st) === k && f.rd === 'desc' ? 'asc' : (k === 'name' ? 'asc' : 'desc') });
    const maxV = Math.max(...areas.map(a => a[f.st]));
    const regionTable = h('div', { class: 'scroll' }, h('table', { class: 'data' },
      h('thead', null, h('tr', null,
        sortTh(t('col_region'), 'name', rs, f.rd, sortR),
        sortTh(t('col_n'), 'n', rs, f.rd, sortR, 'num'),
        STATS.map(k => sortTh(t('st_' + k), k, rs, f.rd, sortR, 'num')))),
      h('tbody', null, sortedAreas.map(a => h('tr', pick({ class: `click${a.code === f.sel ? ' on' : ''}` }, () => choose(a.code)),
        h('td', { text: label(a.code) }),
        h('td', { class: 'num muted', text: a.n }),
        STATS.map(k => (k === f.st ? barCell(fmtMetric(f.m, a[k]), a[k], maxV) : h('td', { class: 'num', text: fmtMetric(f.m, a[k]) }))))))));
    out.push(h('div', { class: 'map-grid' },
      h('div', null, choropleth(shapes, areas, few, f, label, choose),
        few.length ? h('p', { class: 'muted small', text: t('regions_few', few.length, f.mn) }) : null),
      h('div', null, regionTable)));

    // drill-down: everyone in the selected area, or the top of the country
    const chosen = f.sel ? all.find(a => a.code === f.sel) : null;
    const list = (chosen ? chosen.rows : rows).slice().sort((a, b) => b[mi] - a[mi]);
    const cols = [...new Set([f.m, 'sal', 'inc', 'sav', 'debt', 'net'])];
    const rankParams = { y: f.y, g: 'all', t: 'a', m: f.m, ro: f.ro };
    if (chosen) rankParams.r = chosen.code;
    const maxP = list.length ? list[0][mi] : 0;
    out.push(h('h2', { id: 'drill' }, chosen ? `${roleLabel(f.ro)} — ${label(chosen.code)} (${chosen.n})` : `${t('people_in')}: ${roleLabel(f.ro)}`,
      chosen ? [' ', h('button', { class: 'linkbtn', onclick: () => choose(chosen.code), text: `× ${t('clear_sel')}` })] : null));
    out.push(h('div', { class: 'table-wrap' }, h('table', { class: 'data' },
      h('thead', null, h('tr', null, h('th', { class: 'num', text: t('col_rank') }), h('th', { text: t('col_name') }),
        h('th', { text: t('col_place') }), cols.map(k => h('th', { class: 'num', title: metricLabel(k), text: shortLabel(k) })))),
      h('tbody', null, list.slice(0, 100).map((r, i) => h('tr', null,
        h('td', { class: 'num rank', text: i + 1 }),
        h('td', { class: 'who' }, h('a', { href: `#/p/${r[C.pid]}`, text: r[C.name] }), h('div', { class: 'pos', text: str(r[C.pos]) })),
        h('td', { class: 'pos place', text: placeName(r[C.loc]) }),
        cols.map(k => (k === f.m ? barCell(fmtMetric(k, r[C[k]]), r[C[k]], maxP) : h('td', { class: 'num', text: fmtMetric(k, r[C[k]]) })))))))));
    out.push(h('div', { class: 'pager' },
      h('span', { class: 'info muted small', text: list.length > 100 ? `1–100 / ${fmtInt(list.length)}` : '' }),
      h('a', { href: '#/rank?' + new URLSearchParams(rankParams), text: t('open_in_rank') })));
    main.replaceChildren(...out);
  }
  await draw();
}

/* Sequential choropleth: white (low) to blue (high), quantile bins; hatched = no data or too few declarations. */
function choropleth(features, areas, few, f, label, onPick) {
  const byCode = new Map(areas.map(a => [a.code, a]));
  const fewBy = new Map(few.map(a => [a.code, a]));
  const vals = areas.map(a => a.v).sort((a, b) => a - b);
  const steps = Math.max(1, Math.min(6, new Set(vals).size));
  const cuts = [];
  for (let i = 1; i < steps; i++) cuts.push(vals[Math.min(vals.length - 1, Math.floor(vals.length * i / steps))]);
  const shade = i => (steps === 1 ? 3 : Math.round(i * 5 / (steps - 1)));
  const bin = v => { let i = 0; while (i < cuts.length && v > cuts[i]) i++; return shade(i); };
  const W = 640, kx = Math.cos(42.75 * Math.PI / 180);
  const [lonMin, lonMax, latMin, latMax] = [22.33, 28.65, 41.22, 44.23];
  const sc = W / ((lonMax - lonMin) * kx), H = Math.round((latMax - latMin) * sc);
  const px = ([lon, lat]) => `${((lon - lonMin) * kx * sc).toFixed(1)},${((latMax - lat) * sc).toFixed(1)}`;
  const ring = r => 'M' + r.map(px).join('L') + 'Z';
  const pathOf = g => (g.type === 'Polygon' ? g.coordinates.map(ring).join('') : g.coordinates.map(p => p.map(ring).join('')).join(''));
  const mi = S.years[f.y].C[f.m], ni = S.years[f.y].C.name;
  const shapes = features.map(g => {
    const a = byCode.get(g.id), w = fewBy.get(g.id);
    const tipNodes = () => (a
      ? [h('div', { class: 'v', text: fmtMetric(f.m, a.v) }), h('div', { text: label(g.id) }),
        h('div', { class: 'k', text: a.n > 1 ? `n=${a.n} · max ${fmtMetric(f.m, a.top[mi], true)} (${a.top[ni]})` : `n=1 · ${a.top[ni]}` })]
      : [h('div', { text: label(g.id) }), h('div', { class: 'k', text: w ? `n=${w.n} (< ${f.mn})` : t('no_data') })]);
    const attrs = { class: a ? `area seq-${bin(a.v)}${f.sel === g.id ? ' picked' : ''}` : `area nodata${f.sel === g.id ? ' picked' : ''}`, d: pathOf(g), ...tipHandlers(tipNodes) };
    return s('path', a || w ? pick({ ...attrs, 'aria-label': `${label(g.id)}: ${a ? fmtMetric(f.m, a.v) : `n=${w.n}`}` }, () => onPick(g.id)) : attrs);
  });
  // the picked area goes last so that its outline is drawn above its neighbours
  shapes.sort((x, y) => x.classList.contains('picked') - y.classList.contains('picked'));
  const defs = s('defs', null, s('pattern', { id: 'hatch', width: 6, height: 6, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' },
    s('rect', { class: 'hatch-bg', width: 6, height: 6 }), s('line', { class: 'hatch-line', x1: 0, y1: 0, x2: 0, y2: 6 })));
  const fmtCut = v => fmtMetric(f.m, v, true);
  const legend = h('div', { class: 'legend' },
    [...Array(steps).keys()].map(i => h('span', { class: 'lg' }, h('i', { class: `sw seq-${shade(i)}` }),
      steps === 1 ? fmtCut(vals[0]) : i === 0 ? `≤ ${fmtCut(cuts[0])}` : i === steps - 1 ? `> ${fmtCut(cuts[steps - 2])}` : `${fmtCut(cuts[i - 1])} – ${fmtCut(cuts[i])}`)),
    h('span', { class: 'lg nd' }, h('i', { class: 'sw nodata' }), t('no_data')));
  return [s('svg', { viewBox: `0 0 ${W} ${H}`, class: 'map', role: 'group', 'aria-label': t('regions_title') }, defs, shapes), legend];
}

/* ------------------------------------------------------------------ outliers */
const OUT_KINDS = ['peer', 'wealth', 'growth', 'spike'];
const fmtRatio = x => (x >= 100 ? fmtInt(x) : new Intl.NumberFormat(loc(), { maximumFractionDigits: 1 }).format(x)) + '×';

async function renderOutliers(params) {
  const app = $('#app');
  app.replaceChildren(h('p', { class: 'muted', text: t('loading') }));
  if (!S.outliers) {
    const d = await getJSON('data/outliers.json');
    S.outliers = { C: Object.fromEntries(d.cols.map((c, i) => [c, i])), rows: d.rows };
  }
  const { C, rows: all } = S.outliers;
  const years = [...new Set(all.map(r => r[C.year]))].sort((a, b) => b - a);
  const f = {
    y: params.get('y') || String(years.includes(defaultYear()) ? defaultYear() : 'all'),
    k: OUT_KINDS.includes(params.get('k')) ? params.get('k') : 'all',
    g: params.get('g') || 'pol',
    ro: params.get('ro') || '',
    r: params.get('r') || '',
    n: PAGE_SIZES.includes(+params.get('n')) ? +params.get('n') : 50,
    pg: Math.max(1, +params.get('pg') || 1),
  };
  const ySel = mkSelect(v => update({ y: v }));
  const kBox = h('div', { class: 'opts' }), gBox = h('div', { class: 'opts' });
  const roSel = mkSelect(v => update({ ro: v }));
  const pSel = mkSelect(v => update({ r: v }));
  const aside = h('aside', { class: 'side' },
    sideHead(() => { location.hash = '#/outliers?y=all'; }),
    field(t('f_year'), ySel), field(t('f_kind'), kBox), field(t('f_group'), gBox),
    field(t('f_role'), roSel), field(t('f_prov'), pSel));
  const main = h('section', { class: 'content' });
  app.replaceChildren(h('div', { class: 'page' }, aside, main));

  function update(change) {
    Object.assign(f, change);
    if (!('pg' in change)) f.pg = 1;
    draw();
  }
  function draw() {
    const T = {
      y: r => f.y === 'all' || String(r[C.year]) === String(f.y),
      k: r => f.k === 'all' || r[C.kind] === f.k,
      g: r => inGroup(f.g, r[C.group]),
      ro: r => !f.ro || r[C.role] === f.ro,
      r: r => !f.r || (f.r.length === 3 ? provOf(r[C.loc]) === f.r : r[C.loc] === f.r),
    };
    const keys = Object.keys(T);
    let fac;
    for (let i = 0; i < 3; i++) {
      fac = { y: new Map(), k: new Map(), g: new Map(), ro: new Map(), r: new Map() };
      for (const r of all) {
        const ok = Object.fromEntries(keys.map(k => [k, T[k](r)]));
        const others = skip => keys.every(k => k === skip || ok[k]);
        if (others('y')) countBy(fac.y, String(r[C.year]));
        if (others('k')) countBy(fac.k, r[C.kind]);
        if (others('g')) countBy(fac.g, r[C.group]);
        if (others('ro')) countBy(fac.ro, r[C.role]);
        if (others('r')) countBy(fac.r, provOf(r[C.loc]));
      }
      if (f.ro && !fac.ro.get(f.ro)) { f.ro = ''; continue; }
      if (f.r && !fac.r.get(provOf(f.r))) { f.r = ''; continue; }
      break;
    }
    const p = new URLSearchParams(Object.entries(f).filter(([k, v]) => v !== '' && !(k === 'pg' && v === 1) && !(k === 'n' && v === 50)));
    history.replaceState(null, '', '#/outliers?' + p);

    const sum = m => [...m.values()].reduce((a, b) => a + b, 0);
    fillSelect(ySel, [['all', withCount(t('all_years'), sum(fac.y))], ...years.filter(y => fac.y.get(String(y)) || String(y) === String(f.y))
      .map(y => [y, withCount(String(y), fac.y.get(String(y)) || 0)])], f.y);
    fillRadios(kBox, 'ok', [['all', t('all_kinds'), sum(fac.k)], ...OUT_KINDS.map(k => [k, KIND_OUT[S.lang][k][0], fac.k.get(k) || 0])], f.k, v => update({ k: v }));
    fillRadios(gBox, 'og', [['pol', t('g_pol'), POLITICAL.reduce((a, g) => a + (fac.g.get(g) || 0), 0)],
      ...GROUPS.filter(g => fac.g.get(g) || g === f.g).map(g => [g, groupLabel(g), fac.g.get(g) || 0]),
      ['all', t('g_all'), sum(fac.g)]], f.g, v => update({ g: v }));
    fillSelect(roSel, roleOptions(fac.ro, t('all_roles')), f.ro);
    fillSelect(pSel, provinceOptions(fac.r), provOf(f.r) || '');

    let rows = all.filter(r => keys.every(k => T[k](r)));
    rows = rows.sort((a, b) => (a[C.kind] === 'spike') - (b[C.kind] === 'spike') || b[C.ratio] - a[C.ratio]);
    const pages = Math.max(1, Math.ceil(rows.length / f.n));
    if (f.pg > pages) f.pg = pages;
    const start = (f.pg - 1) * f.n;
    const refKey = r => (r[C.kind] === 'wealth' || r[C.kind] === 'growth' ? 'inc' : r[C.metric]);
    main.replaceChildren(
      h('h1', { text: t('outliers_title') }),
      h('p', { class: 'sub', text: t('outliers_lede') }),
      h('details', { class: 'explain' }, h('summary', { text: t('kinds_help') }),
        h('ul', null, OUT_KINDS.map(k => h('li', null, h('b', { text: KIND_OUT[S.lang][k][0] }), ' — ', KIND_OUT[S.lang][k][1])))),
      h('div', { class: 'toolbar' },
        h('span', { class: 'muted', text: `${fmtInt(rows.length)} ${t('flags')}` }), h('span', { class: 'grow' }),
        h('label', null, t('per_page'), mkSelectWith(PAGE_SIZES.map(n => [n, n]), f.n, v => update({ n: +v })))),
      h('div', { class: 'table-wrap' }, h('table', { class: 'data' },
        h('thead', null, h('tr', null, h('th', { text: t('col_name') }), h('th', { text: t('col_year') }),
          h('th', { text: t('col_what') }), h('th', { class: 'num', text: t('col_value') }), h('th', { class: 'num', text: t('col_ref') }),
          h('th', { class: 'num', text: '×' }))),
        h('tbody', null, rows.slice(start, start + f.n).map(r => h('tr', null,
          h('td', { class: 'who' }, h('a', { href: `#/p/${r[C.pid]}?tab=decl&d=${r[C.file]}`, text: r[C.name] }),
            h('div', { class: 'pos', text: [r[C.role] !== 'other' ? roleLabel(r[C.role]) : '', placeName(r[C.loc])].filter(Boolean).join(' · ') })),
          h('td', { class: 'nowrap', text: r[C.kind] === 'growth' ? `${r[C.from_year]}→${r[C.year]}` : r[C.year] }),
          h('td', null, h('span', { class: `tag ${r[C.kind] === 'spike' ? '' : 'warn'}`, text: KIND_OUT[S.lang][r[C.kind]][0] }), ' ', outlierText(r, C), ' ',
            h('a', { class: 'small', href: `${REGISTER}/${r[C.folder]}/${r[C.file]}.xml`, target: '_blank', rel: 'noopener', text: t('original') })),
          h('td', { class: 'num', text: fmtMetric(r[C.metric], r[C.value]) }),
          h('td', { class: 'num muted', text: fmtMetric(refKey(r), r[C.ref]) }),
          h('td', { class: 'num', text: fmtRatio(r[C.ratio]) })))))),
      pager(rows.length, f.pg, f.n, p2 => { update({ pg: p2 }); scrollTo(0, 0); }));
  }
  draw();
}

const NATIONAL_ROLES = ['mp', 'mep', 'minister', 'deputy_minister', 'pm', 'deputy_pm'];
function outlierText(r, C) {
  const bg = S.lang === 'bg';
  const k = r[C.metric];
  const m = shortLabel(k).replace('*', '');
  const v = fmtMetric(k, r[C.value], true);
  const ref = fmtMetric(r[C.kind] === 'peer' || r[C.kind] === 'spike' ? k : 'inc', r[C.ref], true);
  const country = bg ? 'страната' : 'the country';
  const where = NATIONAL_ROLES.includes(r[C.role]) ? country : provName(provOf(r[C.loc])) || country;
  const years = new Intl.NumberFormat(loc(), { maximumFractionDigits: 0 }).format(r[C.ratio]);
  switch (r[C.kind]) {
    case 'peer': return bg
      ? `${m}: ${fmtRatio(r[C.ratio])} медианата (${ref}) на ${r[C.n]} души със същата длъжност в ${where}`
      : `${m}: ${fmtRatio(r[C.ratio])} the median (${ref}) of ${r[C.n]} people in the same role in ${where}`;
    case 'wealth': return bg
      ? `спестявания ${v} — колкото ${years} години деклариран доход (${ref} за годината)`
      : `savings of ${v}, as much as ${years} years of declared income (${ref} that year)`;
    case 'growth': return bg
      ? `${m.toLowerCase()}: ръст ${v} за ${r[C.from_year]}–${r[C.year]}, а декларираният доход за периода е ${ref}`
      : `${m.toLowerCase()} grew by ${v} from ${r[C.from_year]} to ${r[C.year]}; declared income over the period was ${ref}`;
    default: return bg
      ? `${m.toLowerCase()} ${v} само в тази година (най-много ${ref} в съседните) — вероятно грешка при попълване`
      : `${m.toLowerCase()} of ${v} in this year only (at most ${ref} in the years around it) — probably a typing error`;
  }
}

/* ------------------------------------------------------------------ person: compare two years */
const PROPERTY_KINDS = ['real_estate', 'land'], VEHICLE_KINDS = ['vehicles', 'boats', 'veh_other', 'machinery'];

/* Property or vehicle rows of one declaration, keyed by what identifies them (type, place, area / make). */
function assetItems(d, kinds) {
  const out = new Map();
  for (const [si, rows] of d.tb || []) {
    const sc = S.meta.schemas[si];
    if (!kinds.includes(sc.kind)) continue;
    const col = (...keys) => sc.cols.findIndex(c => keys.some(k => c.toLowerCase().includes(k)));
    const isVeh = !PROPERTY_KINDS.includes(sc.kind);
    const idx = isVeh ? [col('вид на превозното', 'вид на земеделската', 'вид'), col('марка')]
      : [col('вид на имота', 'вид'), col('местонахождение'), col('община'), col('площ')];
    const unit = sc.kind === 'land' ? ' дка' : ' м²';
    for (const r of rows) {
      const parts = idx.map((i, j) => (i >= 0 && r[i] ? (!isVeh && j === 3 ? r[i] + unit : r[i]) : '')).filter(Boolean);
      const key = norm(parts.join(' ')).replace(/[^a-zа-я0-9]/g, '');
      if (!key) continue;
      const e = out.get(key) || out.set(key, { label: parts.join(', '), n: 0 }).get(key);
      e.n++;
    }
  }
  return out;
}
function onlyIn(x, y) {   // items y has that x does not (repeated as many times as y has more of them)
  const res = [];
  for (const [k, e] of y) for (let i = (x.get(k) || { n: 0 }).n; i < e.n; i++) res.push(e.label);
  return res;
}

function comparePanel(series) {
  if (series.length < 2) return h('p', { class: 'muted', text: t('p_none') });
  let a = series[0].y, b = series[series.length - 1].y;
  const body = h('div');
  const yearSel = (val, set) => mkSelectWith(series.map(d => [d.y, `${d.y} · ${TYPE_LABEL[S.lang][d.t] || d.t}`]), val, v => { set(+v); draw(); });
  const wrap = h('div', { class: 'compare' },
    h('div', { class: 'toolbar' },
      h('label', null, t('cmp_from'), yearSel(a, v => { a = v; })),
      h('label', null, t('cmp_to'), yearSel(b, v => { b = v; }))),
    body);
  function draw() {
    const A = series.find(d => d.y === a), B = series.find(d => d.y === b);
    const keys = ['inc', 'sal', 'bank', 'sav', 'debt', 'fin', 're_n', 'land_n', 're_v', 'veh_n', 'net'];
    const sign = x => (x > 0 ? '+' : x < 0 ? '−' : '');
    const rows = keys.map(k => {
      const va = A.m[k] || 0, vb = B.m[k] || 0, dlt = vb - va;
      const pct = va > 0 ? (dlt / va) * 100 : null;
      return h('tr', null, h('td', { text: metricLabel(k) }), h('td', { class: 'num', text: fmtMetric(k, va) }), h('td', { class: 'num', text: fmtMetric(k, vb) }),
        h('td', { class: 'num', text: dlt ? sign(dlt) + fmtMetric(k, Math.abs(dlt)) : '–' }),
        h('td', { class: 'num muted', text: pct == null || !dlt ? '–' : `${sign(pct)}${fmtInt(Math.abs(pct))}%` }));
    });
    const out = [h('div', { class: 'table-wrap' }, h('table', { class: 'data' },
      h('thead', null, h('tr', null, h('th', { text: '' }),
        h('th', { class: 'num', text: `${A.y} · ${TYPE_LABEL[S.lang][A.t] || A.t}` }), h('th', { class: 'num', text: `${B.y} · ${TYPE_LABEL[S.lang][B.t] || B.t}` }),
        h('th', { class: 'num', text: t('cmp_delta') }), h('th', { class: 'num', text: '%' }))),
      h('tbody', null, rows)))];
    if (a < b) {
      const between = series.filter(d => d.y > a && d.y <= b);
      const income = between.reduce((sum, d) => sum + (d.m.inc || 0), 0);
      const missing = b - a - between.length;
      const dSav = (B.m.sav || 0) - (A.m.sav || 0), dNet = (B.m.net || 0) - (A.m.net || 0);
      out.push(h('p', { class: 'small' },
        t('cmp_income', a, b, fmtMetric('inc', income)), missing > 0 ? ` ${t('cmp_missing', missing)}` : '', ' ',
        t('cmp_change', sign(dSav) + fmtMetric('sav', Math.abs(dSav)), sign(dNet) + fmtMetric('net', Math.abs(dNet))), ' ',
        dSav > 0 && dSav > income ? h('span', { class: 'tag warn', text: t('cmp_exceeds') }) : null));
    }
    const pa = assetItems(A, PROPERTY_KINDS), pb = assetItems(B, PROPERTY_KINDS);
    const va = assetItems(A, VEHICLE_KINDS), vb = assetItems(B, VEHICLE_KINDS);
    const list = (title, items) => (items.length ? h('div', null, h('h4', { text: `${title} (${items.length})` }),
      h('ul', { class: 'items' }, items.slice(0, 40).map(i => h('li', { text: i })))) : null);
    const lists = [list(t('cmp_new_props', B.y), onlyIn(pa, pb)), list(t('cmp_gone_props', B.y), onlyIn(pb, pa)),
      list(t('cmp_new_veh', B.y), onlyIn(va, vb)), list(t('cmp_gone_veh', B.y), onlyIn(vb, va))].filter(Boolean);
    if (lists.length) out.push(h('div', { class: 'item-diff' }, lists), h('p', { class: 'muted small', text: t('cmp_items_note') }));
    body.replaceChildren(...out);
  }
  draw();
  return wrap;
}

/* ------------------------------------------------------------------ declaration warnings */
const WARN_NOTES = {
  bg: { 'leva/euro mixed up': 'левове и евро са разменени', 'amount and equivalent disagree': 'сумата и равностойността се различават',
    'descriptive amount': 'сумата е описана с думи, използвана е равностойността', huge: 'нереалистично голяма сума', 'total row': 'ред „общо“, повтарящ другите редове', currency: 'непозната валута', amount: 'неразчетена сума' },
  en: { 'leva/euro mixed up': 'leva and euro swapped', 'amount and equivalent disagree': 'amount and equivalent disagree',
    'descriptive amount': 'amount given in words, the equivalent is used', huge: 'implausibly large amount', 'total row': 'a “total” row repeating the other rows', currency: 'unknown currency', amount: 'unreadable amount' },
};
const JUDGEMENT_NOTES = ['leva/euro mixed up', 'amount and equivalent disagree', 'descriptive amount'];
function parseWarn(w) {
  const i = w.indexOf(':');
  const kind = w.slice(0, i), rest = w.slice(i + 1);
  const note = Object.keys(WARN_NOTES.en).find(k => rest === k || rest.startsWith(k + ':')) || '';
  let raw = note ? rest.slice(note.length + 1) : rest;
  raw = note === 'huge' ? fmtMetric('inc', +raw) : raw.split('|').filter(Boolean).join(' / ');
  return { judgement: JUDGEMENT_NOTES.includes(note),
    text: `${KIND_LABEL[S.lang][kind] || kind}: ${WARN_NOTES[S.lang][note] || note}${raw ? ` (${raw})` : ''}` };
}
function warnNotes(list) {
  const ws = list.map(parseWarn);
  const calls = ws.filter(w => w.judgement), left = ws.filter(w => !w.judgement);
  return [
    left.length ? h('p', { class: 'note', text: `${t('warn_rows')} ${left.map(w => w.text).join('; ')}` }) : null,
    calls.length ? h('p', { class: 'note', text: `${t('warn_calls')} ${calls.map(w => w.text).join('; ')}` }) : null,
  ].filter(Boolean);
}

/* ------------------------------------------------------------------ about */
function renderAbout() {
  const m = S.meta;
  const bg = S.lang === 'bg';
  const P = (...x) => h('p', null, ...x);
  const link = (href, text) => h('a', { href, target: '_blank', rel: 'noopener', text: text || href });
  const body = bg ? [
    h('h1', { text: t('about_title') }),
    P('Източник: ', link(m.register + '/', 'Публичен регистър на декларациите'), ' на Комисията за противодействие на корупцията (КПК). Регистърът публикува всяка декларация като XML файл. Тук са изтеглени и обработени всички ', fmtInt(m.declarations), ' декларации (от ', fmtInt(m.listed), ' в списъците) за ', fmtInt(m.people), ' лица — от 2015 до 2026 г.'),
    h('h2', { text: 'Какво включват стойностите' }),
    h('ul', null,
      h('li', null, 'Всички стойности са за домакинството: декларатора, съпруга/та или лицето на фактическо съжителство и ненавършилите пълнолетие деца, както са вписани в декларацията.'),
      h('li', null, 'Доходи — сумата на всички редове в таблицата за доходи (трудови, от стопанска дейност, наеми, продажби, други) за декларатора и съпруга/та. Преди 2018 г. формулярът включва само доходите извън заеманата длъжност.'),
      h('li', null, 'Спестявания — налични пари + банкови сметки + вложения във фондове. Валутните суми са превърнати по курса на ЕЦБ в края на годината на декларацията, левовете — по фиксирания курс 1,95583.'),
      h('li', null, 'Всички суми се показват в евро (или в лева с превключвателя „лв.“), включително в таблиците на всяка декларация: цени, доходи и равностойности, вписани в лева във формулярите до 2025 г., са превърнати по същия начин, по който влизат в общите стойности. Оригиналът се вижда при посочване на сумата или с „Суми както са декларирани“.'),
      h('li', null, 'Нетни финансови активи — спестявания + вземания + ценни книжа + дялове в дружества − задължения.'),
      h('li', null, '* Деклариран нетен капитал — нетните финансови активи + цената на придобиване на имоти, земи и превозни средства. Цената на придобиване може да е много по-ниска от пазарната (наследство, дарение, стари покупки), затова това е груба оценка, а не пазарна стойност.'),
      h('li', null, 'Имоти, купени преди 1999 г. с цена над 1 000 000, се приемат за вписани в стари лева (деноминация 1000:1).'),
    ),
    h('h2', { text: 'Региони, длъжности и отклонения' }),
    h('ul', null,
      h('li', null, 'Длъжността се определя от текста „длъжност“ и институцията (кмет, зам.-кмет, общински съветник, народен представител, съдия и т.н.), а мястото — от институцията или от общината в категорията на регистъра. Сравненията по региони използват само ежегодните декларации; регион с по-малко от 3 декларации не се оцветява.'),
      h('li', null, 'Отклоненията се откриват автоматично по четири правила: над колегите (същата длъжност и област, по медиана и MAD върху логаритмите), спестявания спрямо доход, ръст над дохода и еднократен скок. Сравненията с дохода се правят само когато има деклариран доход. Отклонението не е обвинение — често е наследство, продажба или грешка при попълване.'),
      h('li', null, 'При няколко декларации за една година се взима ежегодната, после тази от редовния регистър (не от проверка), после последно подадената. Коригиращите декларации често съдържат само поправените таблици и се показват отделно.'),
    ),
    h('h2', { text: 'Как се проверява разчитането' }),
    h('ul', null,
      h('li', null, 'Всяка клетка от всяка декларация се проверява според колоната си: суми, валути, години, дати, идеални части, видове имоти и коли, правни основания, произход на средствата, места и т.н. Всяка стойност се отбелязва като разчетена, празна, „няма“ (декларирано е, че няма нищо), невалидна (разпозната като грешна за колоната — напр. година в полето за сума) или неизвестна.'),
      h('li', null, 'Неизвестни стойности не се допускат: автоматичните тестове се провалят, докато за всяка не бъде добавено правило и тестов пример. Невалидните стойности не влизат в сборовете.'),
      h('li', null, 'Ако някой е вписал ЕГН в клетка (напр. в полето за име), то се скрива навсякъде като „##########“.'),
      h('li', null, 'Няколко декларации от 2015–2016 г. посочват и съпруга и децата. Тези данни се проверяват, но не се показват, защото членовете на семейството не са публични лица.'),
      h('li', null, 'Когато формулярът на регистъра е отбелязал декларацията с „Неуспешна валидация“, това се показва при декларацията.'),
    ),
    h('h2', { text: 'Ограничения' }),
    h('ul', null,
      h('li', null, 'Декларациите се попълват ръчно и съдържат грешки (напр. сума в стотинки или изписан IBAN). Единични редове над 250 млн. € се изключват от сборовете; всичко останало е както е декларирано. Винаги може да отворите оригинала от бутона „Оригинал ↗“.'),
      h('li', null, 'Лицата са обединени по пълното име, защото ЕГН не се публикува. Съвпадащи имена може да смесят декларации на различни хора.'),
      h('li', null, 'Декларациите за интереси (без имущество) се показват само на страницата на лицето.'),
      h('li', null, 'Някои файлове от списъците липсват на сървъра на регистъра и не могат да бъдат изтеглени.'),
    ),
    P(`Данните са обработени на ${m.built}.`),
  ] : [
    h('h1', { text: t('about_title') }),
    P('Source: the ', link(m.register + '/', 'public register of declarations'), ' of the Bulgarian Anti-Corruption Commission (КПК). The register publishes every declaration as an XML file. All ', fmtInt(m.declarations), ' declarations (of ', fmtInt(m.listed), ' listed) for ', fmtInt(m.people), ' people, from 2015 to 2026, were downloaded and parsed.'),
    h('h2', { text: 'What the numbers include' }),
    h('ul', null,
      h('li', null, 'Every value is per household: the declarant, their spouse or partner, and minor children, as entered in the declaration.'),
      h('li', null, 'Income — the sum of all rows in the income table (employment, business, rent, sales, other) for the declarant and the spouse. Before 2018 the form only asked for income outside the public position.'),
      h('li', null, 'Savings — cash + bank accounts + investment and pension funds. Foreign currency is converted at the ECB year-end rate of the declaration year; leva at the fixed 1.95583 per euro.'),
      h('li', null, 'Every amount is shown in euro (or in leva with the “лв.” switch), in each declaration’s tables too: prices, income and equivalents typed in leva on the forms up to 2025 are converted the same way they enter the totals. Point at an amount to see it as typed, or tick “Amounts as declared”.'),
      h('li', null, 'Net financial assets — savings + receivables + securities + company shares − debts.'),
      h('li', null, '* Declared net worth — net financial assets + the purchase price of property, land and vehicles. Purchase prices can be far below market value (inheritance, gifts, old purchases), so treat this as a rough indicator, not a valuation.'),
      h('li', null, 'Property bought before 1999 with a price over 1,000,000 is taken to be in pre-1999 leva (1000:1 redenomination).'),
    ),
    h('h2', { text: 'Regions, roles and outliers' }),
    h('ul', null,
      h('li', null, 'The role comes from the position text and the institution (mayor, deputy mayor, municipal councillor, MP, judge and so on), and the place from the institution or from the municipality in the register’s category. Regional comparisons use annual declarations only; a region with fewer than 3 declarations is left uncoloured.'),
      h('li', null, 'Outliers are found automatically by four rules: above peers (same role and province, median and MAD on log values), savings vs income, growth beyond income, and one-year spikes. Comparisons with income are made only when some income is declared. An outlier is not an accusation: it is often an inheritance, a sale or a typing error.'),
      h('li', null, 'When a year has several declarations, the annual one is used, then the one from the regular register (not from an audit), then the latest filed. Corrections often hold only the corrected tables and are shown separately.'),
    ),
    h('h2', { text: 'How the reading is checked' }),
    h('ul', null,
      h('li', null, 'Every cell of every declaration is checked against its column: amounts, currencies, years, dates, ownership shares, property and vehicle types, legal grounds, source of funds, places and so on. Each value is marked as read, empty, “none” (the declarant wrote that there is nothing), invalid (recognised as wrong for its column, e.g. a year in an amount field) or unknown.'),
      h('li', null, 'Unknown values are not allowed: the automated tests fail until each has a rule and a test case. Invalid values are left out of totals.'),
      h('li', null, 'Where someone typed a personal ID number (ЕГН) into a cell, for example in a name field, it is hidden everywhere as “##########”.'),
      h('li', null, 'A few declarations from 2015–2016 also name the spouse and the children. Those details are checked but not shown, because family members are not public figures.'),
      h('li', null, 'When the register’s form marked a declaration “validation failed”, the declaration shows a note saying so.'),
    ),
    h('h2', { text: 'Limitations' }),
    h('ul', null,
      h('li', null, 'Declarations are typed by hand and contain mistakes (an amount in stotinki, an IBAN in the amount field). Single rows above €250 million are left out of totals; everything else is shown as declared. Every declaration links to its original via “Original ↗”.'),
      h('li', null, 'People are matched by full name because personal ID numbers are not published. Namesakes may be merged.'),
      h('li', null, 'Declarations of interests (no assets) appear only on the person page.'),
      h('li', null, 'A few files listed in the register are missing on its server and could not be downloaded.'),
    ),
    P(`Data processed on ${m.built}.`),
  ];
  $('#app').replaceChildren(h('div', { class: 'prose' }, body));
}

/* ------------------------------------------------------------------ search box */
function setupSearch() {
  const input = $('#q'), box = $('#qres');
  let sel = -1, items = [];
  const close = () => { box.classList.add('hidden'); sel = -1; };
  async function run() {
    const q = norm(input.value);
    if (q.length < 2) { close(); return; }
    const people = await loadPeople();
    const terms = q.split(' ');
    const hits = [];
    for (const r of people) {
      if (terms.every(x => r.key.includes(x))) {
        hits.push(r);
        if (hits.length > 400) break;
      }
    }
    const score = r => (r.key.startsWith(q) ? 0 : 1) * 10 + (POLITICAL.includes(r[2]) ? 0 : 5);
    hits.sort((a, b) => score(a) - score(b) || (b[5] || 0) - (a[5] || 0));
    items = hits.slice(0, 25);
    sel = -1;
    box.replaceChildren(...(items.length ? items.map(r => h('a', { href: `#/p/${r[0]}`, role: 'option', onclick: close },
      h('span', null, r[1], h('div', { class: 'meta', style: 'text-align:left', text: str(r[4]) })),
      h('span', { class: 'meta', text: `${GROUP_LABEL[S.lang][r[2]] || ''}${r[5] ? ' · ' + r[5] : ''}` }))) : [h('a', { text: t('no_results') })]));
    box.classList.remove('hidden');
  }
  input.addEventListener('input', debounce(run, 120));
  input.addEventListener('focus', () => { loadPeople(); if (input.value.length >= 2) run(); });
  input.addEventListener('keydown', e => {
    const links = [...box.querySelectorAll('a[href]')];
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      sel = Math.max(0, Math.min(links.length - 1, sel + (e.key === 'ArrowDown' ? 1 : -1)));
      links.forEach((a, i) => a.classList.toggle('sel', i === sel));
    } else if (e.key === 'Enter') {
      const a = links[Math.max(0, sel)];
      if (a) { location.hash = a.getAttribute('href'); close(); input.blur(); }
    } else if (e.key === 'Escape') { close(); input.blur(); }
  });
  document.addEventListener('click', e => { if (!e.target.closest('.search')) close(); });
  // "/" jumps to the search box from anywhere but a text field
  document.addEventListener('keydown', e => {
    if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.target.closest('input, select, textarea, [contenteditable]')) return;
    e.preventDefault();
    input.focus();
    input.select();
  });
}

/* ------------------------------------------------------------------ chrome */
function applyChrome() {
  document.documentElement.lang = S.lang;
  document.title = t('brand');
  document.querySelectorAll('[data-i18n]').forEach(el => { el.textContent = t(el.dataset.i18n); });
  $('.brand').replaceChildren(t('brand'), ' ', h('span', { text: t('brand_sub') }));
  $('#q').placeholder = t('search_ph');
  $('#q').title = S.lang === 'bg' ? 'Клавиш: /' : 'Shortcut: /';
  document.querySelectorAll('#curSeg button').forEach(b => b.classList.toggle('on', b.dataset.cur === S.cur));
  document.querySelectorAll('#langSeg button').forEach(b => b.classList.toggle('on', b.dataset.lang === S.lang));
  if (S.meta) {
    $('#foot').replaceChildren(
      S.lang === 'bg' ? 'Източник: ' : 'Source: ',
      h('a', { href: S.meta.register + '/', target: '_blank', rel: 'noopener', text: 'register.cacbg.bg' }),
      ` · ${fmtInt(S.meta.declarations)} ${S.lang === 'bg' ? 'декларации' : 'declarations'} · ${fmtInt(S.meta.people)} ${S.lang === 'bg' ? 'лица' : 'people'} · ${S.meta.built} · `,
      h('a', { href: '#/about', text: t('nav_about') }));
  }
}

async function main() {
  document.querySelectorAll('#curSeg button').forEach(b => b.addEventListener('click', () => {
    S.cur = b.dataset.cur; localStorage.setItem('cur', S.cur); applyChrome(); route();
  }));
  document.querySelectorAll('#langSeg button').forEach(b => b.addEventListener('click', () => {
    S.lang = b.dataset.lang; localStorage.setItem('lang', S.lang); applyChrome(); route();
  }));
  // a click outside an open drop-down menu closes it
  document.addEventListener('click', e => {
    document.querySelectorAll('details.menu[open]').forEach(d => { if (!d.contains(e.target)) d.open = false; });
  });
  applyChrome();
  setupSearch();
  try {
    await loadMeta();
  } catch (e) {
    $('#app').replaceChildren(h('p', { class: 'note', text: `${t('error')} (data/meta.json). Run scripts/build.py, then serve the site folder over HTTP.` }));
    return;
  }
  applyChrome();
  window.addEventListener('hashchange', route);
  route();
}
main();
