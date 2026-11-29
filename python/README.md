# Listract

**Listract = List + Extract.** Structural list extraction from raw HTML: decide whether the page is a list, identify the main list container, and return cleaned entries as one shared JSON model.

The Python package bundles the extraction model. No separate model download is required.

## Install

```bash
pip install listract
```

Requires Python 3.9 or newer.

## Quickstart

```python
from listract import ListExtractor

extractor = ListExtractor()
result = extractor.extract_html(html)

print(result["status"])       # list / no_list
print(result["action"])       # e.g. fast_list
print(result["entries"])      # cleaned list entries
```

`ListExtractor()` loads the bundled model from inside the wheel. Set `LIST_EXTRACT_MODEL_DIR` only when overriding it with a custom model.

## What it returns

Listract returns a shared JSON contract covering:

- page-level `status` (`list` / `no_list`)
- production `action`
- the selected list container
- cleaned entries and their links
- manifest and verification helpers

## Links

- Repository: https://github.com/isesword/Listract
- Documentation: https://isesword.github.io/Listract/
- Chinese README: https://github.com/isesword/Listract/blob/main/README.zh-CN.md
- Issues: https://github.com/isesword/Listract/issues

## License

MIT
