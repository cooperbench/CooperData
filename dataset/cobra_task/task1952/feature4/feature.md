**Title**: Add MarkFlagsAtLeast for minimum flag requirements

**Pull Request Details**

**Description**:
This feature introduces the `MarkFlagsAtLeast` method to enforce that a minimum number of flags from a specific set are provided when a command is invoked. It expands Cobra's flag grouping capabilities beyond mutual exclusion and "all-or-nothing" requirements.

**Technical Background**:
While Cobra previously supported requiring all flags in a group to be set together or ensuring flags were mutually exclusive, it lacked a mechanism to require a specific subset of flags (e.g., "at least 2 out of 5"). This is often necessary for commands that have multiple optional parameters but require a minimum threshold of configuration to operate.

**Solution**:
The implementation adds `MarkFlagsAtLeast(n int, flagNames ...string)`, which stores requirements using a new `cobra_annotation_at_least_required` annotation. The validation logic was updated to parse these annotations, extract the required count `n`, and verify the number of flags set by the user. Additionally, the shell completion logic was updated to dynamically mark flags as required if the minimum threshold for their group has not yet been met.

**Files Modified**
- `flag_groups.go`