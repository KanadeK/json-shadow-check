# Contributing

Open an issue with a small, synthetic reproduction before proposing new behavior.
Do not upload real credentials, private exports or proprietary backup data.
Keep public APIs deterministic and update examples when behavior changes.

```sh
python -m venv .venv
# POSIX: . .venv/bin/activate
# PowerShell: .venv/Scripts/Activate.ps1
python -m pip install -e .
python -m pip install ruff==0.17.2 coverage==7.17.0 build==1.6.1
python -m unittest discover -s tests -v
python -m coverage run -m unittest discover -s tests
python -m coverage report -m
python -m ruff check .
python -m ruff format --check .
python -m build
```

Maintainer review is required for changes. CI only tests and builds; it never
commits changes or automatically merges pull requests. See SECURITY.md for
private vulnerability reports and docs/design.md for the supported contract.
