# Contributing to Listract

Thanks for helping improve Listract. This project favors small, testable changes over broad rewrites.

## Development setup

```bash
git clone https://github.com/isesword/Listract.git
cd Listract
pip install -e python

cd go
go test ./...
```

## Before opening a pull request

1. Keep Python 3.9+ compatibility.
2. Run `PYTHONPATH=python python -m unittest discover -s python/tests -v`.
3. Run `cd go && go test ./... && go vet ./...`.
4. If you changed the model, run `python tools/sync_model.py` and `python tools/sync_model.py --check`.
5. Update both `README.md` and `README.zh-CN.md` when public behavior or installation changes.
6. Do not add site-specific selectors, host allowlists, or threshold patches that hide a model error.

## Commit style

Use a short imperative subject. Examples:

- `fix: handle empty candidate sets`
- `feat: expose input health in Go`
- `docs: explain parity residuals`

## Design boundaries

Listract is a library, not an HTTP service. Go does not call Python, Python does not call Go, and neither runtime uses CGO to embed CPython. The Go core receives HTML from its caller; it does not fetch pages.

## Reporting

Use the issue forms for reproducible bugs and feature requests. For security reports, follow [SECURITY.md](SECURITY.md) instead of opening a public issue.
