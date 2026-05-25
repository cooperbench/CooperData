**Title**: Variable expansion in defaults and enhanced Options merging

Currently, when the `expand` option is used, environment variables within `envDefault` values or values provided via the `Environment` map in `Options` are not always resolved. The library should ensure that variable expansion (e.g., `$VAR` or `${VAR}`) is applied to these values, allowing for dynamic defaults like `envDefault:"${HOST}:8080"`.

The `Options` struct should support two new fields: `PrefixTagName` and `DefaultValueTagName`. These allow users to change the tags used for prefixes (currently hardcoded to `envPrefix`) and default values (currently hardcoded to `envDefault`).

When using `ParseWithOptions` or `ParseAsWithOptions`, the provided `Options` should be merged into the default configuration. This merging should be comprehensive: non-zero values in the user-provided `Options` should overwrite defaults, and map fields (specifically `FuncMap`) should have their entries merged rather than the entire map being replaced.

The logic for identifying slices of structs should be updated to correctly handle both direct slices (`[]MyStruct`) and pointers to slices (`*[]MyStruct`), ensuring they are processed recursively as intended.

Finally, the function `ParseAsithOptions` should be renamed to `ParseAsWithOptions` to correct a typo in the public API.

**Files to modify**: env.go