**Title**: Improve Greek (el) locale relative time and month abbreviations

The Greek locale (`el`, `el-gr`) currently formats past relative time strings using a suffix pattern, resulting in outputs like "11 χρόνια πριν". This should be changed to the more natural prefix pattern "πριν από {0}" (e.g., "πριν από 11 χρόνια") to match standard Greek usage.

Additionally, the abbreviated name for May in the Greek locale is currently "Μαϊ". This should be corrected to "Μαΐ" to include the proper accentuation, ensuring consistency with the full month name.

**Files to modify**: arrow/locales.py