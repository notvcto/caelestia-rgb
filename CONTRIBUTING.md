# Contributing

Hardware reports help even when you have no code to submit. Compare discovery, the proposed assignment and physical LED behaviour using the [compatibility checklist](docs/compatibility.md).

## Test from the checkout

Use Python 3.11 or later in a virtual environment. Run these commands from the repository root.

```sh
python -m pip install .
python -m unittest discover -s tests -v
python -m caelestia_rgb --help
```

For a local wheel build, install the build requirements in `pyproject.toml` and run `python -m build --wheel --no-isolation`.

Keep hardware out of automated tests. Use temporary XDG directories and mocked OpenRGB calls. Trim discovery fixtures to the relevant device blocks and remove serial numbers, hostnames, usernames and local paths. Never attach a full desktop configuration.

## Submit a change

Explain the observed failure or missing behaviour, how to reproduce it and which checks passed. Include a test for changed behaviour. Separate simulated results from physical tests and identify any hardware you could not check. Update the relevant [wiki pages](docs/README.md) and example TOML when commands or settings change. Keep the README focused on first sync.

New backend proposals should identify hardware, a reproducible discovery mechanism, colour control and a way to prevent two controllers from writing to the same device.

## Release documentation

Edit the Markdown in `docs/`. The Release documentation workflow publishes the latest stable tag’s guides and sidebar to the GitHub Wiki and refreshes the marked release line in the README. Keep the marker in place. Direct Wiki edits to generated pages are overwritten. Remove retired pages from the Wiki when renaming or deleting guides.

For documentation corrections after a release, run **Actions → Release documentation → Run workflow** on main. The manual run uses the guides on main only when the project version matches the latest stable release. If a release is published by another workflow using GitHub’s built-in token, dispatch the documentation workflow explicitly.
