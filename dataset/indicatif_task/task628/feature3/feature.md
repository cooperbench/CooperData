**Title**: {percent} template variable should cap at 99% until exactly finished

Currently, the `{percent}` template variable rounds the progress fraction to the nearest integer. This means a progress bar at 99.6% completion will display as `100%`, which is misleading to users because the task appears finished while it is still running.

The `{percent}` variable should be capped at `99` and only display `100` when the progress bar is completely finished. 

Specific behaviours to ensure:
- If the current position is less than the total length, the maximum percentage shown should be `99` (e.g., 999/1000 should show as 99%, not 100%).
- If the current position is greater than or equal to the total length, it should show `100`.
- If the total length is `0` and the position is `0`, it should show `100`.
- If the total length is unknown (`None`), it should never show `100` (cap at `99` if the calculation would otherwise exceed it).

**Files to modify**: src/lib.rs, src/style.rs