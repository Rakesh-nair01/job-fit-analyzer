"""Export a tailored resume (Markdown) as a Word document or a PDF.

Both use the same simple, ATS-friendly layout: one column, real text (no images or tables),
Calibri/Carlito, a navy name and navy section headings with a rule underneath.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from importlib import resources

NAVY = (0x1F, 0x38, 0x64)
INK = (0x22, 0x22, 0x22)
GREY = (0x55, 0x55, 0x55)
INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|_[^_\s][^_]*_)")


@dataclass
class Block:
    kind: str  # name, contact, heading, subheading, bullet, para
    text: str


def parse_resume(markdown: str) -> list[Block]:
    blocks: list[Block] = []
    seen_heading = False
    for raw in markdown.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line or re.fullmatch(r"[-*_]{3,}", line):
            continue
        line = line.replace("\\$", "$")
        if line.startswith("# "):
            blocks.append(Block("name", line[2:].strip()))
        elif line.startswith("## "):
            seen_heading = True
            blocks.append(Block("heading", line[3:].strip()))
        elif line.startswith(("### ", "#### ")):
            blocks.append(Block("subheading", line.lstrip("#").strip()))
        elif re.match(r"^[-*•]\s+", line):
            blocks.append(Block("bullet", re.sub(r"^[-*•]\s+", "", line)))
        elif not seen_heading and blocks and blocks[0].kind == "name":
            blocks.append(Block("contact", line))
        else:
            blocks.append(Block("para", line))
    return blocks


def runs(text: str) -> list[tuple[str, bool, bool]]:
    """Split '**bold** and *italic*' into (text, bold, italic) runs."""
    out = []
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            out.append((part[2:-2], True, False))
        elif len(part) > 2 and part[0] == part[-1] and part[0] in "*_":
            out.append((part[1:-1], False, True))
        else:
            out.append((part, False, False))
    return out


def plain(text: str) -> str:
    return "".join(t for t, _, _ in runs(text))


def file_stem(markdown: str) -> str:
    name = next((b.text for b in parse_resume(markdown) if b.kind == "name"), "Resume")
    stem = re.sub(r"[^A-Za-z0-9]+", "_", plain(name)).strip("_")
    return f"{stem or 'Resume'}_Tailored_Resume"


# ---------------------------------------------------------------- Word
def to_docx(markdown: str) -> bytes:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Mm, Pt, RGBColor

    doc = Document()
    for section in doc.sections:
        section.page_width, section.page_height = Mm(210), Mm(297)  # A4, same as the PDF
        section.top_margin = section.bottom_margin = Inches(0.6)
        section.left_margin = section.right_margin = Inches(0.7)
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = RGBColor(*INK)
    normal.paragraph_format.space_after = Pt(2)
    normal.paragraph_format.line_spacing = 1.08

    def add_runs(par, text, size=None, color=None, bold=None):
        for chunk, b, i in runs(text):
            r = par.add_run(chunk)
            r.bold = True if bold else b
            r.italic = i
            if size:
                r.font.size = Pt(size)
            if color:
                r.font.color.rgb = RGBColor(*color)

    def rule_below(par):
        p_pr = par._p.get_or_add_pPr()
        borders = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        for k, v in (("w:val", "single"), ("w:sz", "8"), ("w:space", "1"), ("w:color", "1F3864")):
            bottom.set(qn(k), v)
        borders.append(bottom)
        p_pr.append(borders)

    for block in parse_resume(markdown):
        if block.kind == "name":
            p = doc.add_paragraph()
            add_runs(p, block.text, size=20, color=NAVY, bold=True)
            p.paragraph_format.space_after = Pt(2)
        elif block.kind == "contact":
            p = doc.add_paragraph()
            add_runs(p, block.text, size=9.5, color=GREY)
            p.paragraph_format.space_after = Pt(1)
        elif block.kind == "heading":
            p = doc.add_paragraph()
            add_runs(p, block.text.upper(), size=11, color=NAVY, bold=True)
            p.paragraph_format.space_before = Pt(9)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.keep_with_next = True
            rule_below(p)
        elif block.kind == "subheading":
            p = doc.add_paragraph()
            add_runs(p, block.text, size=10.5, bold=True)
            p.paragraph_format.space_before = Pt(5)
            p.paragraph_format.keep_with_next = True
        elif block.kind == "bullet":
            p = doc.add_paragraph(style="List Bullet")
            add_runs(p, block.text)
            p.paragraph_format.space_after = Pt(1.5)
        else:
            p = doc.add_paragraph()
            add_runs(p, block.text)
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    buf = io.BytesIO()
    doc.core_properties.title = file_stem(markdown).replace("_", " ")
    doc.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- PDF
def to_pdf(markdown: str) -> bytes:
    from fpdf import FPDF

    fonts = resources.files("job_fit.fonts")
    pdf = FPDF(format="A4", unit="mm")
    pdf.set_margins(17, 14, 17)
    pdf.set_auto_page_break(True, margin=14)
    with resources.as_file(fonts.joinpath("Carlito-Regular.ttf")) as reg, \
            resources.as_file(fonts.joinpath("Carlito-Bold.ttf")) as bold, \
            resources.as_file(fonts.joinpath("Carlito-Italic.ttf")) as ital:
        pdf.add_font("Carlito", "", str(reg))
        pdf.add_font("Carlito", "B", str(bold))
        pdf.add_font("Carlito", "I", str(ital))
    pdf.set_title(file_stem(markdown).replace("_", " "))
    pdf.add_page()
    width = pdf.epw

    def md(text: str) -> str:
        # fpdf2's markdown: **bold**, __italic__. Escape stray markers first.
        out = []
        for chunk, b, i in runs(text):
            chunk = chunk.replace("**", "").replace("__", "")
            out.append(f"**{chunk}**" if b else f"__{chunk}__" if i else chunk)
        return "".join(out)

    for block in parse_resume(markdown):
        if block.kind == "name":
            pdf.set_font("Carlito", "B", 21)
            pdf.set_text_color(*NAVY)
            pdf.multi_cell(width, 8.5, plain(block.text), new_x="LMARGIN", new_y="NEXT")
        elif block.kind == "contact":
            pdf.set_font("Carlito", "", 9.5)
            pdf.set_text_color(*GREY)
            pdf.multi_cell(width, 4.6, md(block.text), markdown=True, align="L", new_x="LMARGIN", new_y="NEXT")
        elif block.kind == "heading":
            if pdf.get_y() > pdf.h - 32:  # keep a heading with its first lines
                pdf.add_page()
            pdf.ln(2.6)
            pdf.set_font("Carlito", "B", 11)
            pdf.set_text_color(*NAVY)
            pdf.multi_cell(width, 5.4, plain(block.text).upper(), new_x="LMARGIN", new_y="NEXT")
            pdf.set_draw_color(*NAVY)
            pdf.set_line_width(0.35)
            y = pdf.get_y() + 0.3
            pdf.line(pdf.l_margin, y, pdf.l_margin + width, y)
            pdf.ln(1.8)
        elif block.kind == "subheading":
            if pdf.get_y() > pdf.h - 24:
                pdf.add_page()
            pdf.ln(1.2)
            pdf.set_font("Carlito", "B", 10.5)
            pdf.set_text_color(*INK)
            pdf.multi_cell(width, 4.9, md(block.text), markdown=True, align="L", new_x="LMARGIN", new_y="NEXT")
        elif block.kind == "bullet":
            pdf.set_font("Carlito", "", 10.3)
            pdf.set_text_color(*INK)
            x = pdf.l_margin
            pdf.set_x(x + 1.5)
            pdf.cell(4, 4.8, "•")
            pdf.set_x(x + 5.5)
            pdf.multi_cell(width - 5.5, 4.8, md(block.text), markdown=True, align="L", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(0.6)
        else:
            pdf.set_font("Carlito", "", 10.3)
            pdf.set_text_color(*INK)
            pdf.multi_cell(width, 4.8, md(block.text), markdown=True, align="L", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(0.8)
    return bytes(pdf.output())
