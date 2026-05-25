**Title**: Stop searching for configuration files at the user's home directory

Currently, Flake8's configuration discovery logic traverses parent directories looking for `.flake8`, `setup.cfg`, or `tox.ini`. This search only terminates when it reaches the filesystem root.

The search should now also terminate if it reaches the user's home directory. If a configuration file exists in the home directory, it should not be picked up by the upward search from a subdirectory. This prevents global home-directory configurations from unintentionally affecting projects that do not have their own config files.

The comparison between the current search path and the home directory should be resilient to different path representations (e.g., symlinks or different drive mappings) of the same location. If the home directory cannot be determined (for example, if `os.path.expanduser("~")` fails to resolve), the search should continue to the root as it did previously.

**Files to modify**: src/flake8/options/config.py