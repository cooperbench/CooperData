**Title**: monitor command should support excluding messages via regex

The `monitor` subcommand currently allows users to filter messages interactively, but it lacks a way to pre-emptively exclude specific messages from the display via command-line arguments.

A new command-line argument `-E` / `--exclude-regex` should be added to the `monitor` subparser. This option should accept a regular expression. When the monitor is running, any CAN message with a name that matches this regex should be hidden from the display.

The regex matching should be case-insensitive. If an invalid regular expression is provided, the monitor should ignore the filter and function normally rather than crashing. This exclusion logic should take precedence over other visibility filters.

**Files to modify**: src/cantools/subparsers/monitor.py