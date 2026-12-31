import argparse
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

MIME = "application/vnd.oasis.opendocument.text"
NS = {name: f"urn:oasis:names:tc:opendocument:xmlns:{suffix}:1.0"
      for name, suffix in (("office", "office"), ("text", "text"), ("style", "style"),
                           ("fo", "xsl-fo-compatible"), ("manifest", "manifest"))}
NAME_START = (r"A-Z_a-z\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u02ff\u0370-\u037d"
              r"\u037f-\u1fff\u200c-\u200d\u2070-\u218f\u2c00-\u2fef\u3001-\ud7ff"
              r"\uf900-\ufdcf\ufdf0-\ufffd\U00010000-\U000effff")
NAME_RE = re.compile(f"[{NAME_START}][{NAME_START}0-9.\\-\\u00b7\\u0300-\\u036f\\u203f-\\u2040]*")
INVALID_XML = re.compile(r"[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")
SPACE = re.compile(r" +|\r\n|[\r\n\t]")


def shape(value, required, optional, path):
    if type(value) is not dict or not required <= value.keys() or not value.keys() <= required | optional:
        raise ValueError(f"{path}: unexpected or missing fields")


def name(value, path):
    if type(value) is not str or NAME_RE.fullmatch(value) is None:
        raise ValueError(f"{path}: expected an XML NCName")
    return value


def style_properties(spec, path):
    props = {}
    for key, attr, on, off in (("hidden","text:display","none","true"),
                               ("outline","style:text-outline","true","false"),
                               ("shadow","fo:text-shadow","1pt 1pt","none")):
        if key in spec:
            if type(spec[key]) is not bool:
                raise ValueError(f"{path}.{key}: expected true or false")
            props[attr] = on if spec[key] else off
    if "relief" in spec:
        relief = spec["relief"]
        if relief not in ("embossed", "engraved", "none"):
            raise ValueError(f"{path}.relief: expected embossed, engraved or none")
        props["style:font-relief"] = relief
    if "strike" in spec:
        strike = spec["strike"]
        if strike not in ("double","single","none"):
            raise ValueError(f"{path}.strike: expected double, single or none")
        props["style:text-line-through-style"] = "none" if strike == "none" else "solid"
        if strike != "none":
            props["style:text-line-through-type"] = strike
    return props


def declarations(document):
    result = {}
    for i, spec in enumerate(document["styles"], 1):
        path = f"styles[{i}]"
        shape(spec, {"name"}, {"parent","hidden","outline","shadow","relief","strike"}, path)
        key = name(spec["name"], path + ".name")
        if key in result:
            raise ValueError(f"{path}: duplicate style {key!r}")
        parent = name(spec["parent"], path + ".parent") if "parent" in spec else None
        result[key] = (parent, style_properties(spec, path))
    done = set()
    for key in result:
        chain = set()
        current = key
        while current is not None and current not in done:
            if current in chain:
                raise ValueError(f"inheritance cycle at {current!r}")
            if current not in result:
                raise ValueError(f"unknown parent style {current!r}")
            chain.add(current)
            current = result[current][0]
        done.update(chain)
    return result


def root(tag, prefixes):
    prefix = tag.split(":")[0]
    attrs = {f"xmlns:{name}": NS[name] for name in prefixes}
    attrs[f"{prefix}:version"] = "1.3"
    return ET.Element(tag, attrs)


def add_text(element, value):
    pos = 0
    last = None
    for match in SPACE.finditer(value):
        chunk = value[pos:match.start()]
        if last is None:
            element.text = chunk
        else:
            last.tail = chunk
        separator = match.group()
        if separator.startswith(" "):
            attr = {"text:c":str(len(separator))} if len(separator) > 1 else {}
            last = ET.SubElement(element, "text:s", attr)
        elif separator == "\t":
            last = ET.SubElement(element, "text:tab")
        else:
            last = ET.SubElement(element, "text:line-break")
        pos = match.end()
    if last is None:
        element.text = value[pos:]
    else:
        last.tail = value[pos:]


def xml(element):
    return ET.tostring(element, encoding="utf-8", xml_declaration=True)


def build_odt(document: dict) -> bytes:
    shape(document, {"styles","paragraphs"}, set(), "document")
    if type(document["styles"]) is not list or type(document["paragraphs"]) is not list:
        raise ValueError("styles and paragraphs must be arrays")
    styles = declarations(document)
    style_doc = root("office:document-styles", ("office","style","text","fo"))
    container = ET.SubElement(style_doc, "office:styles")
    for key, (parent, props) in styles.items():
        attrs = {"style:name":key, "style:family":"text"}
        if parent is not None:
            attrs["style:parent-style-name"] = parent
        item = ET.SubElement(container, "style:style", attrs)
        if props:
            ET.SubElement(item, "style:text-properties", props)

    content = root("office:document-content", ("office","text"))
    body = ET.SubElement(ET.SubElement(content,"office:body"), "office:text")
    for index, para in enumerate(document["paragraphs"], 1):
        path = f"paragraphs[{index}]"
        shape(para, {"text"}, {"style"}, path)
        text = para["text"]
        if type(text) is not str or INVALID_XML.search(text):
            raise ValueError(f"{path}.text: expected XML-compatible text")
        target = ET.SubElement(body,"text:p")
        if "style" in para:
            key = name(para["style"], path + ".style")
            if key not in styles:
                raise ValueError(f"{path}: unknown style {key!r}")
            target = ET.SubElement(target,"text:span",{"text:style-name":key})
        add_text(target,text)

    manifest = root("manifest:manifest", ("manifest",))
    for path, kind in (("/",MIME), ("content.xml","text/xml"), ("styles.xml","text/xml")):
        attrs = {"manifest:full-path":path, "manifest:media-type":kind}
        if path == "/":
            attrs["manifest:version"] = "1.3"
        ET.SubElement(manifest,"manifest:file-entry",attrs)
    buffer = BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("mimetype", MIME.encode("ascii"), compress_type=ZIP_STORED)
        archive.writestr("content.xml", xml(content))
        archive.writestr("styles.xml", xml(style_doc))
        archive.writestr("META-INF/manifest.xml", xml(manifest))
    return buffer.getvalue()


def write_odt(document: dict, path):
    payload = build_odt(document)
    with Path(path).open("xb") as stream:
        stream.write(payload)


def uniq(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON field {key!r}")
        obj[key] = value
    return obj


def main(argv=None):
    p = argparse.ArgumentParser(description="Create an ODT with named character styles from UTF-8 JSON.")
    p.add_argument("input", help="JSON input file or - for stdin")
    p.add_argument("output", help="a new output file path")
    args = p.parse_args(argv)
    try:
        raw = sys.stdin.buffer.read() if args.input == "-" else Path(args.input).read_bytes()
        doc = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=uniq)
        write_odt(doc, args.output)
    except (ValueError, OSError, RecursionError) as exc:
        p.exit(2, f"odt-styles: {exc}\n")


if __name__ == "__main__":
    main()
