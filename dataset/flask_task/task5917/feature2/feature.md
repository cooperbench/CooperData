**Title**: Support callable for provide_automatic_options in Flask routes

**Pull Request Details**

**Description**:
This change allows the `provide_automatic_options` parameter in Flask's routing system to accept a callable instead of just a boolean. This enables dynamic control over whether Flask automatically generates OPTIONS responses for specific routes based on the application state and defined methods.

**Technical Background**:
By default, Flask automatically adds an OPTIONS response to routes to assist with CORS and API discovery. While this could previously be disabled globally via configuration or per-route using a boolean flag, there was no mechanism to conditionally determine this behavior using logic that depends on the route's specific configuration or the application instance during route registration.

**Solution**:
The `add_url_rule` method (and the `@app.route` decorator) has been updated to handle callables for the `provide_automatic_options` argument. When a callable is provided, it is invoked with the application instance and the set of HTTP methods defined for the route. The resulting boolean determines if "OPTIONS" is added to the route's required methods. This behavior can be triggered by passing the callable directly to the route registration or by attaching it as an attribute to the view function.

**Files Modified**
- `CHANGES.rst`
- `docs/config.rst`
- `src/flask/sansio/app.py`