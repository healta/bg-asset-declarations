# Имущество на политиците: Bulgarian asset declarations

**Website: https://healta.github.io/bg-asset-declarations/**

This project downloads every asset and interest declaration from the public register of the Bulgarian
Anti-Corruption Commission ([register.cacbg.bg](https://register.cacbg.bg/)). It reads every cell of every
declaration and builds a static website with:

- **Rankings** by income, salary, savings, bank money, debts, net worth and other measures. Filters for year,
  declaration type, group, role, province, municipality, name and a minimum value. Each list shows only the
  choices that have entries under the other filters, with counts. The table has a column chooser, sorting on any
  column, the change since any other year, and CSV export.
- **Regions**: a map (white for low values, blue for high) and a sortable table comparing provinces or
  municipalities for one role, e.g. the median savings of mayors per province.
- **Outliers**: declarations far above their peers, savings far above income, growth beyond declared income, and
  one-year spikes.
- **People**: values by year with a chart, every declaration with its tables, and a comparison of any two years.

All money is shown in euro by default, or in leva with a switch. That includes the cells of each declaration's
tables: amounts typed in leva on forms before 2026 are converted the same way they enter the totals, and the text
as typed is in the tooltip or shown with "amounts as declared". The site is in Bulgarian and English.

The register publishes declarations as XML, so the tables, rows and cells are unambiguous. The hard part is
the hand-typed values inside the cells. `scripts/fields.py` checks each one, and the tests fail until every value
is understood (see [Unknowns](#unknowns-every-value-is-understood)).

## Requirements

- Python 3, standard library only (tested with 3.14).
- About 1.2 GB of disk for the raw declarations (gzipped, one file each) and about 380 MB for the site data.
- Reference data for places, from [yurukov/Bulgaria-geocoding](https://github.com/yurukov/Bulgaria-geocoding).
  Copy `municipalities.csv`, `municipalities.geojson`, `provinces.geojson`, `settlements.csv` and
  `settlements_loc.csv` into `data/geo/`.

The downloaded declarations are untrusted input. Run Python with `-I` (isolated mode), as in every command below.

## Running

The repository holds the declarations as downloaded from the register on 2026-12-04 (`data/raw/`) and the site
data built from them (`site/data/`), so a fresh clone can show the site straight away:

```powershell
python -m http.server 8765 --bind 127.0.0.1 --directory site
```

Then open http://127.0.0.1:8765/. To bring the data up to date, run these steps; `fetch.py decls` downloads only
the declarations that are not in `data/raw/` yet. Each step reads the output of the one before it.

```powershell
python -I -X utf8 scripts/fetch.py index       # the folder list and every list.xml index
```

```powershell
python -I -X utf8 scripts/fetch.py decls       # every declaration (resumable; failures go to data/raw/failed.txt)
```

```powershell
python -I -X utf8 scripts/fx.py                # ECB year-end exchange rates -> data/fx.json
```

```powershell
python -I -X utf8 scripts/build.py --strict    # parse everything -> site/data/; exit 1 if any value is unknown
```

```powershell
python -m http.server 8765 --bind 127.0.0.1 --directory site
```

Then open http://127.0.0.1:8765/.

`fetch.py` sends at most 13 requests a second over 8 connections by default (`--rate`, `--workers`) and
identifies itself as `bg-asset-declarations/1.0 (public-register archiver)`. A full download of about 183,000
files (filed from 2015 on) takes roughly four hours. `build.py --limit N` builds from the first N files for a quick look.

The site is plain HTML, CSS and JavaScript with no build step. `site/` can be served from any static host.
Every push to `main` publishes it to GitHub Pages (`.github/workflows/pages.yml`).

## Layout

| Path | What it holds |
|---|---|
| `scripts/fetch.py` | Downloads the register's indexes and declarations to `data/raw/`. |
| `scripts/fields.py` | Every field, its type and its reader; the per-field checker; the unknowns report. |
| `scripts/values.py` | Amounts, number words, currencies, mojibake repair, ЕГН masking. |
| `scripts/geo.py` | Institution or address to municipality and province; position text to role. |
| `scripts/build.py` | Parses every declaration, computes the measures and outliers, writes `site/data/`. |
| `scripts/validate.py` | A report on the money cells, `data/validation.md`. |
| `site/` | The website: `index.html`, `app.js`, `style.css`, and the generated `data/`. |
| `.github/workflows/pages.yml` | Publishes `site/` to GitHub Pages. |
| `tests/` | Unit tests for every reader, the table and column rules, and the whole downloaded corpus. |

## Unknowns: every value is understood

Each value gets one of five statuses:

| Status | Meaning |
|---|---|
| `ok` | Read: a number, a currency, a category, a known place, and so on. |
| `empty` | A blank cell. |
| `none` | The declarant wrote that there is nothing: „не“, „няма“, „-“, or „наследство“ given as a price. |
| `invalid` | Recognised as wrong for its column, with a reason: an area in the share column, the year 2925, a bank name in the amount column. These values are left out of totals. |
| `unknown` | No rule covers the value. |

Unknowns are not allowed. Structural surprises count as unknowns too: a table that no rule classifies, a
column header without a type, an unexpected XML element, an unknown form version, or extra cells.

The register has used several forms:

- Forms filed from 2015 to 2018 have no `ExportVersion`. A few of them, from 2015 and 2016, also name the spouse and
  the children. Those fields are checked like the rest but never published, because family members are not
  public figures.
- `B2` appears on a few forms from early 2018. `C1` (assets) and `A1` (interests) are used since then.
- Before 2018 a disposal table is titled „Отчуждаване на …“; later forms say „Прехвърляне на …“.
- A few exports have every letter of the table titles and column headers replaced by `_`, while the values are
  intact. The text is recovered by its shape (letters as `_`) from the form text of all the other
  declarations in `tests/fixtures/structure.json`. When a shape fits more than one text, the text stays
  masked and is reported as unknown. The one exception is „лева“ against „евро“, which are the same length:
  forms filed before 2026 always use leva.

To run the tests:

```powershell
python -I -X utf8 -m unittest discover -s tests -t .
```

`-I` leaves the current directory off the import path, so single modules are run through `discover` with a
pattern:

```powershell
python -I -X utf8 -m unittest discover -s tests -t . -p "test_fields.py"
```

| Test module | What it checks |
|---|---|
| `test_fields.py` | About 630 cases (field type, value, expected status and reading). Every reader and every vocabulary has at least one case. |
| `test_values.py` | Amounts, number words, currencies, leva and euro mix-ups, mojibake, ЕГН masking. |
| `test_tables.py` | Every table description and column header in `tests/fixtures/structure.json` has a kind and a type, masked ones included. |
| `test_roles_geo.py` | Positions to roles, and places to municipalities. |
| `test_corpus.py` | Every value of every downloaded declaration. It fails on any unknown, and also when a field's invalid share goes above 5%, which points to a broken reader. It writes `data/unknowns-test.md`. Skipped when nothing is downloaded. |

When new declarations arrive:

1. Run `python -I -X utf8 scripts/fields.py --structure` to refresh `tests/fixtures/structure.json` with any
   new tables or columns.
2. Run the tests, or `build.py --strict`. Both list every unknown value, with counts and example files, in
   `data/unknowns-test.md` or `data/unknowns.md`.
3. For each unknown, add a rule to `scripts/fields.py` (a category word, a typo, a value that belongs to a
   related column, or an `invalid` reason), and add a case to `CASES` in `tests/test_fields.py`. Use made-up
   names in test cases.
4. Repeat until the corpus test passes.

`python -I -X utf8 scripts/fields.py 5000` checks a random sample of 5,000 declarations and writes
`data/unknowns-check.md`, which is quicker while working on a rule.

## Privacy

The register does not publish personal ID numbers (ЕГН), but declarants sometimes type them into cells. Any
10-digit number with a valid ЕГН date and check digit is replaced by `##########` before it reaches the site,
the reports or the tests.

## Caveats

- People are matched by full name, because ЕГН is not published, so namesakes may be merged.
- The site shows values as declared. Rows above €250 million are dropped from totals. Rows whose amount and
  equivalent disagree are counted at the lower of the two, with a note.
- A declaration's year is its Year field, checked against the year it was filed. The filing year comes from the
  entry date, else the declaration date, else the year of the register folder that lists it. A filing date
  before 2014 or in the future is a typo. A year typed with a digit too many („20019“) is read with the help of
  the folder year.
- Corrections often hold only the corrected tables. For each year the site uses the annual declaration from the
  regular register, filed last, and shows the others in the person's list.
- An outlier is a pointer for a closer look, not an accusation. Every declaration links to its original.
