**Title**: Make monitor filter case-sensitive by default and add --case-insensitive flag

The `cantools monitor` command currently uses a case-insensitive filter for messages. This behavior is hardcoded and cannot be toggled, which prevents users from filtering for specific case-sensitive names.

The `monitor` subparser should be updated to support a new `--case-insensitive` flag. The default behavior of the monitor's filter should change from case-insensitive to case-sensitive. When the `--case-insensitive` flag is provided, the filter should ignore case (matching the previous hardcoded behavior).

**Files to modify**: src/cantools/subparsers/monitor.py