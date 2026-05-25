**Title**: Flask test client pushes preserved contexts in incorrect order

When using the Flask test client as a context manager (e.g., `with client:`), contexts preserved during requests—particularly during redirect chains with `follow_redirects=True`—are currently re-pushed onto the internal stack in reverse order. 

This causes the `session`, `request`, and other context-bound globals to reflect the state of the initial request in a chain rather than the final response. The client should instead re-push these contexts in the order they were encountered so that the most recent state is at the top of the stack.

**Files to modify**: src/flask/testing.py