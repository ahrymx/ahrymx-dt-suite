# Podman output fixtures

**Written from documented shape, not captured.** Every JSON document in this
directory was hand-written from podman's documented `--format json` output,
because the machine this package was developed on has no podman and neither does
CI's `debian:trixie-slim` container. The repo's house style is captured real
output, and these are the exception; the reason is recorded here rather than in
each file so the files stay valid JSON.

Replace them with real output on a box that has podman:

    podman images --format json            > images.json
    podman ps -a --format json             > containers.json
    podman system df --format json         > system-df.json
    podman search --format json debian     > search.json
    podman image inspect debian:trixie-slim > image-inspect.json

`system-df-humanised.json` has no real counterpart to capture: it is the shape
*older* podman emitted, with sizes as strings like `"1.7GB"` instead of the
`RawSize` integers current versions give. `_bytes_from` reads both, and that is
the only thing keeping an older podman from reporting every size as zero.

Expected values live beside the assertions in `tests/test_engine.py`, not here.
