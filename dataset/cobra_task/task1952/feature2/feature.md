**Title**: Add MarkFlagsOneRequired for flag group validation

**Pull Request Details**

**Description**:
This patch introduces the `MarkFlagsOneRequired` method to Cobra, allowing developers to define a set of flags where at least one must be present during command execution. This expands Cobra's flag group validation capabilities alongside existing mutual exclusivity and "required together" constraints.

**Technical Background**:
CLI applications often require users to provide at least one option from a specific category, such as choosing between different output formats or resource identifiers. Previously, developers had to implement this logic manually within the command's execution block; this change integrates that logic into Cobra's standard flag validation pipeline, making it more declarative and consistent.

**Solution**:
A new internal annotation `cobra_annotation_one_required` was added to track these flag groups. The `ValidateFlagGroups` function was updated to collect flags marked with this annotation and verify that at least one flag in each group is set. Additionally, the documentation was updated to show how `MarkFlagsOneRequired` can be combined with `MarkFlagsMutuallyExclusive` to enforce an "exactly one" constraint.

**Files Modified**
- `flag_groups.go`
- `site/content/user_guide.md`