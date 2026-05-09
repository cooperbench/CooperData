**Title**: Support Custom Display Names for Root Commands

**Pull Request Details**

**Description**:
This change introduces a mechanism to override the displayed name of a root command using a specific annotation. This allows CLI tools that function as plugins for other systems, such as `kubectl` plugins, to display accurate usage strings in help text and error messages.

**Technical Background**:
In Cobra, the `CommandPath()` method generates the full string representation of a command's hierarchy, which is used extensively in help text, error messages, and shell completions. Previously, the root of this path was strictly tied to the command's name or the executable's filename, making it difficult to accurately represent tools that are invoked as subcommands of another binary (e.g., a binary named `kubectl-plugin` that is actually invoked as `kubectl plugin`).

**Solution**:
A new constant `CommandDisplayNameAnnotation` was added to the package. The `CommandPath()` method was modified to check for this annotation on the root command; if present, the annotation's value is used as the base of the command path instead of the command's name. This change ensures that all downstream generated text (help, usage, etc.) reflects the intended invocation syntax.

**Files Modified**
- `command.go`