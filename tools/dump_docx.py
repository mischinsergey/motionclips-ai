import sys
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from docx.oxml.ns import qn


def iter_block_items(parent):
    body = parent.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, parent)
        elif child.tag == qn("w:tbl"):
            yield Table(child, parent)


def dump(path):
    doc = Document(path)
    ti = 0
    for block in iter_block_items(doc):
        if isinstance(block, Paragraph):
            t = block.text.strip()
            if not t:
                continue
            style = block.style.name if block.style is not None else ""
            prefix = f"[{style}] " if style and style.lower() != "normal" else ""
            print(prefix + t)
        else:
            ti += 1
            print(f"\n<<<TABLE {ti}>>>")
            for row in block.rows:
                cells = []
                prev = None
                for c in row.cells:
                    if prev is not None and c._tc is prev:
                        continue
                    prev = c._tc
                    cells.append(c.text.replace("\n", " / ").strip())
                print(" | ".join(cells))
            print(f"<<<END TABLE {ti}>>>\n")


if __name__ == "__main__":
    import io
    buf = io.StringIO()
    old = sys.stdout
    sys.stdout = buf
    try:
        dump(sys.argv[1])
    finally:
        sys.stdout = old
    with open(sys.argv[2], "w", encoding="utf-8", newline="\n") as f:
        f.write(buf.getvalue())
