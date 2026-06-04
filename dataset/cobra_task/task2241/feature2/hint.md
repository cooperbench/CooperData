Add a public `HelpFormat string` field to the `Command` struct (near the other groups/config fields), then add a JSON branch at the top of `Help()`: when `HelpFormat == "json"`, encode a struct with `json:"name"` and `json:"short"` to `c.OutOrStdout()` and return, skipping the template path entirely. In `InitDefaultHelpCmd`, register a persistent flag `--help-format` (default `"text"`) on the root's `PersistentFlags()` — but only if it hasn't been registered yet. Inside the `help` subcommand's `RunE`, after resolving the target command, check if `--help-format` was explicitly changed and if so copy its value onto the target command's `HelpFormat` before calling `cmd.Help()` — this lets the flag override any value pre-set on the struct.

The JSON output must be exactly `{"name":"<cmd>","short":"<Short>"}` with those key names and ordering. Import `"encoding/json"` at the top of the file.

File: `command.go`
