# Style Inheritance ODT

Create a new OpenDocument Text file containing named character styles and paragraphs. A child style can turn off a property inherited from its parent. Omission and an explicit off value have different meanings in both the input and the generated XML.

## Create a document

Requires Python 3.11+ with its standard library. Run from this directory:

```sh
python odt_styles.py examples/styles.json sample.odt
```

Pass `-` for the input path to read UTF-8 JSON from stdin. The output path must be new; the writer opens it exclusively and never replaces an existing file. Invalid input and file errors exit with status 2. The document is validated and built in memory before the output file is created.

The top-level object contains two arrays, `styles` and `paragraphs`. A style has a unique XML NCName in `name` and an optional `parent` referencing another declared character style. Forward references are supported; missing parents and inheritance cycles are errors. Each paragraph contains a `text` string and may specify a `style` name. The writer applies a character style to the paragraph's text using a named `text:span`. Paragraphs without a style are plain text.

```json
{
  "styles": [
    {"name": "Marked", "shadow": true, "strike": "double"},
    {"name": "Clear", "parent": "Marked", "shadow": false, "strike": "none"},
    {"name": "FollowParent", "parent": "Marked"}
  ],
  "paragraphs": [
    {"text": "Explicitly cleared", "style": "Clear"},
    {"text": "Inherits both marks", "style": "FollowParent"}
  ]
}
```

## Property encoding

| JSON property | Values | Local `style:text-properties` attributes |
| --- | --- | --- |
| hidden | true / false | `text:display="none"` / `"true"` |
| outline | true / false | `style:text-outline="true"` / `"false"` |
| shadow | true / false | `fo:text-shadow="1pt 1pt"` / `"none"` |
| relief | embossed / engraved / none | `style:font-relief` carries the specified value |
| strike | single / double | `style:text-line-through-style="solid"` plus `style:text-line-through-type="single"` or `"double"` |
| strike | none | `style:text-line-through-style="none"`; no line-through type |

Omitting a property emits no local override for it. JSON null and numeric stand-ins for booleans are rejected. Unknown or duplicate keys are errors. Unicode and XML text characters are preserved. Spaces are encoded with `text:s`, tabs with `text:tab`, and line breaks with `text:line-break`. CRLF and CR normalize to a single line break.

## Python interface

```python
from odt_styles import build_odt, write_odt

document = {"styles": [], "paragraphs": [{"text": "Hello, 世界"}]}
archive_bytes = build_odt(document)
write_odt(document, "new-document.odt")
```

`build_odt` returns the complete ZIP as bytes. The archive starts with an uncompressed `mimetype` entry, followed by `content.xml`, `styles.xml` and `META-INF/manifest.xml`. This small writer generates new text documents. It does not read or modify existing office files, render pages, or support images, rich spans within a paragraph, or page layout settings.

## Provenance and verification

[WordCraft issue #12686](https://github.com/storytold/wordcraft/issues/12686) concerns loss of explicit character-style off values during saving. The [upstream craft-libs writer reference](https://github.com/storytold/craft-libs/blob/c09cc994ba803972cbf7ae7f0c911035a6f43ce4/crates/odf/src/text/writer/props.rs#L8-L60) identifies the relevant serialization path. This project is an independent implementation. The property mappings follow the [OASIS OpenDocument 1.3 schema specification](https://docs.oasis-open.org/office/OpenDocument/v1.3/OpenDocument-v1.3-part3-schema.html).

```sh
python -B -m unittest -v test_odt_styles
```

Tests use synthetic text. They reopen each ZIP and inspect its local header, manifest, XML attributes, style references and decoded whitespace. They also cover invalid cycles, invalid references, explicit off versus inherited values, and exclusive output creation.

In a separate validation run, the example and 432 combinations of style options passed the OASIS 1.3 RELAX NG schemas for [document XML](https://docs.oasis-open.org/office/OpenDocument/v1.3/os/schemas/OpenDocument-v1.3-schema.rng) and the [package manifest](https://docs.oasis-open.org/office/OpenDocument/v1.3/os/schemas/OpenDocument-v1.3-manifest-schema.rng). Office application rendering has not been tested.

An [optional patch for the pinned craft-odf writer](PATCH.md) is included for maintainers.

[MIT license](LICENSE) · Copyright 2026 david99inlinz-ai
