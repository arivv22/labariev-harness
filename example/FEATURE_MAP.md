# Feature map

| Feature | Entry point | Preconditions | Action | Evidence |
| --- | --- | --- | --- | --- |
| Print a retry decision | `python3 app.py 0` | Local Python, no state | Supply attempt counts 0 and 2 | stdout is retry, exit 0 |
| Stop retrying | `python3 app.py 3` | Three attempts already used | Supply 3 | stdout is stop, exit 0 |
