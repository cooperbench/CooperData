**Title**: Support JSON format for help output

Currently, help output is exclusively text-based. Commands should support an alternative JSON format to allow for programmatic consumption of help information.

The `Command` struct should include a new public field `HelpFormat` (string). The supported values are `"text"` (the default) and `"json"`. When `HelpFormat` is set to `"json"`, calling the `Help()` method should output a JSON object to the command's designated output writer instead of the standard template-based text. This JSON object must contain the keys `"name"` and `"short"`, corresponding to the command's name and short description.

A new persistent flag `--help-format` should be automatically registered when the default help command is initialized for a command tree. This flag should default to `"text"`. When the `help` subcommand is invoked (e.g., `app help mycmd --help-format json`), the logic should detect the flag and ensure the target command's help is rendered in the requested format.

If a developer manually sets the `HelpFormat` field on a `Command` instance in code, that setting should be respected when `Help()` is called.

**Files to modify**: command.go