**Title**: Add Armenian locale support (`hy`, `hy-am`)

Currently, the Armenian language is not supported for humanizing dates or formatting localized strings. A new locale should be implemented to support the Armenian language under the codes `hy` and `hy-am`.

The locale should provide the following translations:
- **Timeframes**: "now" should be `հիմա`. Singular units for second, minute, hour, day, month, year, and week should be `վայրկյան`, `րոպե`, `ժամ`, `օր`, `ամիս`, `տարին`, and `շաբաթ` respectively. Plural forms should use the `{0}` placeholder followed by the unit (e.g., `{0} վայրկյան`).
- **Relative Time**: Past strings should use the suffix `առաջ` (e.g., `{0} առաջ`). Future strings should use the suffix `ից` (e.g., `{0}ից`).
- **Conjunction**: The word for "and" (`and_word`) should be `Եվ`.
- **Meridians**: AM should be `Ամ` and PM should be `պ.մ.` (case-insensitive mapping).
- **Months**: Full names should be `հունվար`, `փետրվար`, `մարտ`, `ապրիլ`, `մայիս`, `հունիս`, `հուլիս`, `օգոստոս`, `սեպտեմբեր`, `հոկտեմբեր`, `նոյեմբեր`, `դեկտեմբեր`. Abbreviated month names are identical to the full names.
- **Days**: Full names should be `երկուշաբթի`, `երեքշաբթի`, `չորեքշաբթի`, `հինգշաբթի`, `ուրբաթ`, `շաբաթ`, `կիրակի`. Abbreviated names should be `երկ.`, `երեք.`, `չորեք.`, `հինգ.`, `ուրբ.`, `շաբ.`, `կիր.`.

The new locale codes `hy` and `hy-am` should be registered so they are recognized by the library's internal constants and locale mapping logic.

**Files to modify**: arrow/constants.py, arrow/locales.py