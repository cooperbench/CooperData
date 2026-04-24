**Title**: Add AUTOMATIC_METHODS configuration for global route method handling

**Pull Request Details**

**Description**:
This feature introduces the `AUTOMATIC_METHODS` configuration and a corresponding `provide_automatic_methods` parameter for route registration. It allows developers to automatically append specific HTTP methods to routes without explicitly listing them in every decorator.

**Technical Background**:
Flask previously supported automatic `OPTIONS` handling, but adding other methods like `HEAD` or custom extension methods required manual entry for every route. This change provides a centralized way to manage common methods across an application's routing table, ensuring consistency and reducing boilerplate in large APIs.

**Solution**:
The `add_url_rule` method was updated to process a new `provide_automatic_methods` iterable. The implementation resolves which methods to add by checking the method argument, then the view function's attributes, and finally the `AUTOMATIC_METHODS` app config. These methods are normalized to uppercase and merged into the route's required methods during the registration process.

**Files Modified**
- `CHANGES.rst`
- `docs/config.rst`
- `src/flask/sansio/app.py`