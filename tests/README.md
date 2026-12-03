# Tests

| Level | Where | Run |
|---|---|---|
| Repository hygiene, upstream pin | `tools/check-repo.sh`, `tools/check-upstream-pin.sh` | `make check` |
| Upstream Tier III host tests (pinned, unmodified) | `upstream/RadioFoundry/tests/host` | `make test` |
| Upstream whole host suite | the same | `make test-all` |
| Our own tests | here, from phase 2 | not yet |
| Hardware in the loop | upstream `tests/hil` (pytest); **not used** until phase 3 and the owner's go-ahead | n/a |

Every recorded result goes in `research/notes/`, with the pin, the command and the output summary.
