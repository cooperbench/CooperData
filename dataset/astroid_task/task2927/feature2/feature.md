**Title**: Support identity, issubclass, and logical operators in inference constraints

Astroid's constraint system, used to narrow types during inference within conditional blocks, currently misses several common Python patterns. Support should be added for identity checks, subclass checks, and logical compositions.

**New Constraints**
- **`IdentityConstraint`**: Should represent `is` and `is not` expressions. It should match when a node is compared against an operand using these operators. The constrained node may appear on either side of the comparison (`node is operand` or `operand is node`); the other side is taken as the operand. If the operand is `None`, it should typically defer to the existing `NoneConstraint` to avoid redundancy.
- **`IssubclassConstraint`**: Should represent `issubclass(node, classinfo)` calls. It should correctly handle cases where `classinfo` is a single class or a tuple of classes.

**Logical Composition**
The constraint discovery mechanism should be updated to traverse logical expressions recursively:
- **`not`** expressions should invert the constraints of their operands.
- **`and`** expressions should yield constraints from all sub-expressions when the condition is evaluated in a positive context (e.g., the `if` branch).
- **`or`** expressions should yield constraints from all sub-expressions when the condition is evaluated in a negative context (e.g., the `else` branch or when the `or` is inside a `not`).

**Identity Matching**
The logic for determining if two nodes match should be updated to recognize when two nodes are identical, facilitating more accurate identity constraints.

**Files to modify**: astroid/constraint.py