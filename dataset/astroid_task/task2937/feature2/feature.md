**Title**: Expand inference for random.sample, random.choice, and random.choices

Astroid's brain for the `random` module currently only handles `random.sample()` and is limited to `List`, `Set`, and `Tuple` inputs. It should be expanded to support more functions and string literals.

The following improvements should be implemented in the `random` brain:

1.  **Support Strings**: `random.sample`, `random.choice`, and `random.choices` should support string literals (`nodes.Const`). When a string is provided as the population/sequence, it should be treated as a sequence of its individual characters.
2.  **Implement `random.choice(seq)`**: This should infer a single element from the provided sequence.
3.  **Implement `random.choices(population, k=1)`**: This should infer a `List` node containing `k` elements sampled from the population (with replacement). The parameter `k` should be supported as both a positional argument (the second argument) and a keyword argument.
4.  **Update `random.sample(population, k)`**: It should be updated to support strings as the population.

For all these functions, the "population" or "sequence" can be a `List`, `Set`, `Tuple`, or a string `Const`. If the input is a string, the inferred result(s) should be `Const` nodes representing the characters. 

If the arguments are invalid (e.g., `k` is larger than the population in `sample`, or `k` is not an integer), or if the elements of the sequence are uninferable, the inference should fall back to default behavior.

**Files to modify**: astroid/brain/brain_random.py