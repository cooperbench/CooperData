**Title**: Support keyword arguments in block calls and add introspection properties to BlockReference

Currently, when calling a block (e.g., via `super()` or `self.blockname()`), any keyword arguments passed are ignored. The block always executes with the current template context. Additionally, there is no public API to check if a block has a parent or to see its current depth in the inheritance stack.

`BlockReference` (and its async counterpart) should be updated to accept keyword arguments. When arguments are provided, the block should execute within a derived context containing those values, overriding the existing context for that specific call. This allows patterns like `{{ super(val=new_val) }}` to pass data up the inheritance chain.

Furthermore, `BlockReference` should expose the following public properties:
- `has_parent`: A boolean that is `True` if there is a parent block available in the inheritance stack (i.e., if calling `super()` would return a valid block instead of `Undefined`).
- `depth`: An integer representing the current depth of the block in the inheritance stack.

Example usage in a template:
```jinja
{% extends "parent.html" %}
{% block content %}
  {# Pass a specific value to the parent block #}
  {{ super(title="Child Title") }}

  {# Introspect the block state #}
  {% if self.content.has_parent %}
    Inheritance Depth: {{ self.content.depth }}
  {% endif %}
{% endblock %}
```

**Files to modify**: src/jinja2/runtime.py