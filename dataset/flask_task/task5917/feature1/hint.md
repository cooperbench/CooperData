The fix is in `add_url_rule` in `src/flask/sansio/app.py`, around where `provide_automatic_options` gets resolved. The current logic checks the global config only after both the kwarg and the view function attribute are `None`, but then gates `required_methods.add("OPTIONS")` inside that same `None` branch — so an explicit `True` passed as the kwarg or set on the view function never actually adds `OPTIONS` to the route.

The structural change needed: keep the two-level fallback (kwarg → view func attr → config), but move `required_methods.add("OPTIONS")` outside that nested block so it fires whenever the resolved value is `True`, regardless of which level set it. The config-based resolution should also drop the redundant `provide_automatic_options = True` assignment inside the inner branch — just let the boolean expression (checking `"OPTIONS" not in methods and self.config[...]`) be the resolved value directly.

When `provide_automatic_options=True` is explicitly set on a route and `app.config["PROVIDE_AUTOMATIC_OPTIONS"]` is `False`, the route must still respond to OPTIONS with `200` and an `Allow` header of `{"GET", "HEAD", "OPTIONS"}`.

File: `src/flask/sansio/app.py`
