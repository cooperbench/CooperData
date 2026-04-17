**Title**: Add support for partitioned session cookies (CHIPS)

**Pull Request Details**

**Description**:
This change introduces support for the `Partitioned` cookie attribute (part of the CHIPS standard) for Flask sessions via a new `SESSION_COOKIE_PARTITIONED` configuration option. This allows session cookies to function correctly in third-party contexts, such as within iframes, as browsers phase out traditional third-party cookies.

**Technical Background**:
As browsers move toward deprecating unpartitioned third-party cookies to improve privacy, the Cookies Having Independent Partitioned State (CHIPS) standard allows developers to opt-in to "partitioned" cookies. These cookies are tied to the top-level site where they were initially set, preventing cross-site tracking while still allowing necessary functionality in embedded contexts. Partitioned cookies require the `Secure` attribute to be set.

**Solution**:
The implementation adds a `SESSION_COOKIE_PARTITIONED` key to the default Flask configuration (defaulting to `False`). The `SessionInterface` was updated with a `get_cookie_partitioned` method to retrieve this value, and the `save_session` logic was modified to pass the `partitioned` parameter to the underlying `set_cookie` and `delete_cookie` calls. Documentation was also updated to reflect that this attribute is only valid when served over HTTPS.

**Files Modified**
- `CHANGES.rst`
- `docs/config.rst`
- `src/flask/app.py`
- `src/flask/sessions.py`