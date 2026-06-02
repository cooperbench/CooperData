**Title**: RTL support for locales and addition of Divehi (dv) locale

Locales currently lack a way to specify text direction, which is necessary for correct rendering of humanized strings in Right-to-Left (RTL) languages. Additionally, the Divehi (Maldivian) locale is missing.

The `Locale` base class should include a `direction` attribute, defaulting to `"ltr"`. The existing `ArabicLocale`, `FarsiLocale`, and `HebrewLocale` should be updated to set `direction = "rtl"`.

When a locale's direction is `"rtl"`, the `describe()` and `describe_multi()` methods should prepend the Unicode Right-to-Left Mark (RLM) character (`\u200f`) to the resulting string. This should occur regardless of whether `only_distance` is true or false.

A new `DivehiLocale` should be implemented with the following requirements:
- **Names**: `dv`, `dv-mv`
- **Direction**: `rtl`
- **Translations**:
    - `past`: `{0} ކުރިން`
    - `future`: `{0} ފަހުން`
    - `and_word`: `އަދި`
    - `timeframes`: now (`މިހާރު`), second (`ސިކުންތެއް`), seconds (`{0} ސިކުންތު`), minute (`މިނެޓެއް`), minutes (`{0} މިނެޓު`), hour (`ގަޑިއިރެއް`), hours (`{0} ގަޑިއިރު`), day (`ދުވަހެއް`), days (`{0} ދުވަސް`), week (`ހަފްތާއެއް`), weeks (`{0} ހަފްތާ`), month (`މަހެއް`), months (`{0} މަސް`), year (`އަހަރެއް`), years (`{0} އަހަރު`).
- **Month Names**: ޖެނުއަރީ, ފެބްރުއަރީ, މާރިޗު, އޭޕްރީލް, މޭ, ޖޫން, ޖުލައި, އޯގަސްޓު, ސެޕްޓެމްބަރު, އޮކްޓޯބަރު, ނޮވެމްބަރު, ޑިސެމްބަރު.
- **Day Names**: ހޯމަ, އަންގާރަ, ބުދަ, ބުރާސްފަތި, ހުކުރު, ހޮނިހިރު, އާދީއްތަ.

Finally, `dv` and `dv-mv` should be added to the set of locales that support dehumanization.

**Files to modify**: arrow/constants.py, arrow/locales.py