**Title**: Add Support for Dependent Flags in Cobra

**Pull Request Details**

**Description**:
This feature introduces the `MarkFlagsDependent` method to the Cobra library, allowing developers to define mandatory dependencies between flags. If a specific "primary" flag is provided by the user, all "dependent" flags must also be provided.

**Technical Background**:
Cobra provides several mechanisms for flag validation, such as `MarkFlagsRequiredTogether` and `MarkFlagsMutuallyExclusive`. However, there was no built-in way to express a directional dependency where the presence of one flag necessitates the presence of others, without requiring all of them to be used together in every scenario.

**Solution**:
The implementation adds a new internal annotation `cobra_annotation_dependent_flags` and a public method `MarkFlagsDependent(flagName string, dependents ...string)`. 
- The method validates that all specified flags exist at definition time, panicking if they do not.
- During command execution, `ValidateFlagGroups` now calls a new `validateDependentFlags` helper.
- If the primary flag is detected as "changed" (set by the user), the validator checks if all dependent flags are also "changed." If any are missing, it returns a formatted error listing the missing requirements.

**Files Modified**
- `flag_groups.go`
- `site/content/user_guide.md`