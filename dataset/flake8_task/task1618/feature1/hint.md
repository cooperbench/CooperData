Modify `_find_config_file` in `src/flake8/options/config.py`. The upward directory walk already breaks when it reaches the filesystem root — you need to also break when the walk reaches the user's home directory.

Add a small helper (e.g. `_stat_key`) that returns `(st_ino, st_dev)` from `os.stat` — this is the symlink-resilient way to compare two paths without relying on string equality. Resolve the home directory once at the top of `_find_config_file` using `os.path.expanduser("~")`; on Windows (or any env where the home can't be determined), `expanduser` returns the literal string `"~"` — treat that as "home unknown" and skip the home check. Track the `_stat_key` of the current directory as you walk upward, and break out of the loop if the next directory's stat matches either the root (already-walked stat equals parent stat) or the home directory stat.

File: `src/flake8/options/config.py`
