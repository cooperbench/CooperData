**Title**: Add --filter-regex argument to monitor subparser

The `monitor` command currently starts with an empty filter by default. Users who want to filter CAN messages must manually type a regex into the interface after the tool has launched.

The `monitor` subparser should support a new optional argument `-f` (or `--filter-regex`). When this argument is provided, the monitor should initialize with the specified regex already applied to the message list. The filter should be compiled at startup so that the filtered view is visible immediately upon launch.

Example usage:
```bash
cantools monitor --filter-regex ".*Engine.*" my_database.kcd
```

**Files to modify**: src/cantools/subparsers/monitor.py