from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZIP_STORED, ZipFile

from odt_styles import MIME, NS, build_odt

ROOT = Path(__file__).parent
SAMPLE = json.loads((ROOT/"examples/styles.json").read_bytes())


def q(prefix, local):
    return "{"+NS[prefix]+"}"+local


def decode_text(element):
    parts=[element.text or ""]
    for child in element:
        if child.tag == q("text","s"):
            parts.append(" "*int(child.get(q("text","c"),"1")))
        elif child.tag == q("text","tab"):
            parts.append("\t")
        elif child.tag == q("text","line-break"):
            parts.append("\n")
        else:
            parts.append(decode_text(child))
        parts.append(child.tail or "")
    return "".join(parts)


class Tests(unittest.TestCase):
    def test_mimetype_local_header_and_manifest(self):
        data=build_odt(SAMPLE)
        self.assertEqual(data[:4],b"PK\x03\x04")
        filename_size,extra_size=struct.unpack_from("<HH",data,26)
        self.assertEqual((filename_size,extra_size),(8,0))
        self.assertEqual(data[30:38],b"mimetype")
        self.assertTrue(data[38:].startswith(MIME.encode()))
        with ZipFile(BytesIO(data)) as archive:
            self.assertIsNone(archive.testzip())
            first=archive.infolist()[0]
            self.assertEqual((first.filename,first.compress_type),("mimetype",ZIP_STORED))
            manifest=ET.fromstring(archive.read("META-INF/manifest.xml"))
            entries={e.attrib[q("manifest","full-path")]:e.attrib[q("manifest","media-type")] for e in manifest}
            self.assertEqual(entries,{"/":MIME,"styles.xml":"text/xml","content.xml":"text/xml"})

    def test_true_false_omitted_and_enums(self):
        doc=deepcopy(SAMPLE)
        doc["styles"].reverse()
        with ZipFile(BytesIO(build_odt(doc))) as archive:
            root=ET.fromstring(archive.read("styles.xml"))
            parent=root.find("office:styles",NS)
            assert parent is not None
            styles={s.attrib[q("style","name")]:s for s in parent}
            def props(key):
                node=styles[key].find("style:text-properties",NS)
                assert node is not None
                return node.attrib
            self.assertEqual(styles["Visible"].get(q("style","parent-style-name")),"Base")
            self.assertEqual(styles["Visible"].get(q("style","family")),"text")
            pairs=[("text","display","none","true"),("style","text-outline","true","false"),
                   ("fo","text-shadow","1pt 1pt","none"),("style","font-relief","embossed","none"),
                   ("style","text-line-through-style","solid","none")]
            for prefix,key,on,off in pairs:
                self.assertEqual((props("Base")[q(prefix,key)],props("Visible")[q(prefix,key)]),(on,off))
            self.assertNotIn(q("style","text-line-through-type"),props("Visible"))
            self.assertEqual(props("Base")[q("style","text-line-through-type")],"double")
            self.assertEqual(props("Inset")[q("style","text-line-through-type")],"single")
            self.assertEqual(props("Inset")[q("style","font-relief")],"engraved")
            self.assertIsNone(styles["Inherited"].find("style:text-properties",NS))

    def test_content_and_unicode_names(self):
        original="  试 & < >  🙂\t\r\n第二行\n  "
        doc={"styles":[{"name":"样式"}],"paragraphs":[{"text":original,"style":"样式"},{"text":""}]}
        with ZipFile(BytesIO(build_odt(doc))) as archive:
            content=ET.fromstring(archive.read("content.xml"))
            paragraphs=content.findall(".//text:p",NS)
            self.assertEqual(len(paragraphs),2)
            span=paragraphs[0].find("text:span",NS)
            assert span is not None
            self.assertEqual(span.attrib[q("text","style-name")],"样式")
            self.assertEqual(decode_text(paragraphs[0]),original.replace("\r\n","\n"))
            self.assertEqual(decode_text(paragraphs[1]),"")

    def test_invalid_document(self):
        for styles,paragraphs in [
            ([{"name":"A","parent":"B"},{"name":"B","parent":"A"}],[]),
            ([{"name":"A","parent":"B"}],[]),([{"name":"A"},{"name":"A"}],[]),
            ([{"name":"A","outline":0}],[]),([{"name":"A","shadow":None}],[]),
            ([{"name":"A","relief":"raised"}],[]),([{"name":"A","strike":True}],[]),
            ([{"name":"bad name"}],[]),([], [{"text":"x","style":"none"}]),
            ([],[{"text":"bad\0"}]), ([],[{"text":"x","styel":"A"}])]:
            with self.subTest(styles=styles,paragraphs=paragraphs),self.assertRaises(ValueError):
                build_odt({"styles":styles,"paragraphs":paragraphs})

    def test_cli_new_file_only(self):
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/"sample.odt"
            cmd=[sys.executable,"-B",str(ROOT/"odt_styles.py")]
            r=subprocess.run(cmd+["-",str(target)],input=b'{"styles":[],"styles":[],"paragraphs":[]}',capture_output=True)
            self.assertEqual(r.returncode,2)
            self.assertFalse(target.exists())
            good=subprocess.run(cmd+[str(ROOT/"examples/styles.json"),str(target)],capture_output=True)
            self.assertEqual(good.returncode,0,good.stderr)
            before=target.read_bytes()
            again=subprocess.run(cmd+["-",str(target)],input=json.dumps(SAMPLE).encode(),capture_output=True)
            self.assertEqual(again.returncode,2)
            self.assertEqual(target.read_bytes(),before)
