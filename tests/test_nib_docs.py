"""docs/NIB.md (Team A): every ```nib block is a complete file that compiles
without errors or warnings, round-trips, and samples."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from inkwell import nib  # noqa: E402
from inkwell.nib.interp import sample_stroke  # noqa: E402

DOC = ROOT / "docs" / "NIB.md"
BLOCKS = re.findall(r"^( *)```nib\n(.*?)^\1```", DOC.read_text(), flags=re.S | re.M)


def test_docs_have_examples():
    assert len(BLOCKS) >= 10


@pytest.mark.parametrize("i", range(len(BLOCKS)))
def test_docs_example_compiles(i):
    indent, body = BLOCKS[i]
    src = "\n".join(line[len(indent):] for line in body.split("\n"))
    doc = nib.loads(src, str(DOC))
    assert not doc.get("warnings"), doc.get("warnings")
    j1 = json.loads(nib.dumps_json(doc))
    j2 = json.loads(nib.dumps_json(nib.loads(nib.dumps_nib(j1))))
    j1.pop("warnings", None)
    j2.pop("warnings", None)
    assert j1 == j2
    for e in doc["events"]:
        if e["op"] == "stroke":
            sample_stroke(e, 25.4 / 100)


def test_doc_mentions_every_keyword_and_mode():
    text = DOC.read_text()
    from inkwell.nib.parser import KEYWORDS
    from inkwell.nib.interp import MODES
    for kw in KEYWORDS:
        assert f"`{kw}" in text or f" {kw} " in text, kw
    for m in MODES:
        assert f"`{m}`" in text, m
