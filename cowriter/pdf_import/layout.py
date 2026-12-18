# SPDX-License-Identifier: AGPL-3.0-or-later
"""Isolated PDF worker. Read the immutable upload and write a preview or PDF to stdout."""
import base64
from functools import partial
from itertools import groupby
import json
from statistics import median
import sys

if __name__ == "__main__":
    sys.path.insert(0, sys.argv[1])

import pymupdf as pdf


def read_spacing(span):
    chars = span.pop("chars")
    span["text"] = "".join(char["c"] for char in chars)
    letters, spaces = [], []
    for char, following in zip(chars, chars[1:]):
        gap = following["origin"][0] - char["bbox"][2]
        (spaces if char["c"] == " " else letters).append(gap)
    tracking = round(median(letters), 2) if letters else 0
    span["tracking"] = tracking
    span["word_gap"] = round(median(spaces) - tracking, 2) if spaces else 0


def paragraphs(page):
    """Group consecutive, uniform lines. Keep mixed-format runs independently editable."""
    def typography(span):
        return tuple(span[key] for key in ("font", "size", "color", "flags", "alpha"))

    flags = pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES
    for block in page.get_text("rawdict", flags=flags)["blocks"]:
        group = []
        style = None
        for line in block.get("lines", []):
            runs = []
            if line["dir"] == (1, 0) and not line["wmode"]:
                # Some producers emit a separate span for every word and space.
                for _, spans in groupby(line["spans"], key=lambda s: (typography(s), s["origin"][1])):
                    span = next(spans)
                    for part in spans:
                        span["chars"].extend(part["chars"])
                        span["bbox"] = pdf.Rect(span["bbox"]) | pdf.Rect(part["bbox"])
                    runs.append(span)
            if len(runs) != 1 and group:
                yield group
                group = []
            for span in runs:
                read_spacing(span)
                current = typography(span)
                if group and (current != style or span["origin"][1] <= group[-1]["origin"][1]):
                    yield group
                    group = []
                if span["text"].strip() and span["alpha"] == 255:
                    group.append(span)
                    style = current
                    if len(runs) != 1:
                        yield group
                        group = []
        if group:
            yield group


def describe(lines):
    first = lines[0]
    bounds = pdf.Rect(first["bbox"])
    for line in lines[1:]:
        bounds |= pdf.Rect(line["bbox"])
    return {"text": "\n".join(line["text"] for line in lines), "bounds": list(bounds),
            "font": first["font"], "size": first["size"], "color": f'#{first["color"]:06x}',
            "tracking": first["tracking"], "word_gap": first["word_gap"],
            "baselines": [line["origin"][1] for line in lines]}


def original_font(page, name, text):
    def usable(font):
        return font.is_writable and all(font.has_glyph(ord(char)) for char in text)

    for xref, _, _, base, *_ in page.get_fonts():
        base = base.split("+")[-1]
        if base != name and base.removesuffix(" Book").replace(" ", "") != name:
            continue
        data = page.parent.extract_font(xref)[3]
        if data:
            font = pdf.Font(fontbuffer=data)
            if usable(font):
                return font
    if name.lower() in pdf.Base14_fontdict:
        font = pdf.Font(name)
        if usable(font):
            return font
    return None


def replacement(page, line, text, right, substitute):
    font = original_font(page, line["font"], text)
    name = line["font"]
    if not font:
        if not substitute:
            raise ValueError("Original font or glyphs unavailable. Allow a substitute for this block to preview it.")
        name = "Helvetica"
        font = pdf.Font(name)
        if not all(font.has_glyph(ord(char)) for char in text):
            raise ValueError("The substitute font cannot display these characters.")
    x, y = line["origin"]
    size = line["size"]
    tracking, gap = line["tracking"], line["word_gap"]
    width = font.text_length(text, fontsize=size) + tracking * (len(text) - 1) + gap * text[:-1].count(" ")
    if x + width > right + 0.5:
        raise ValueError("Text exceeds the original block width. Shorten it or adjust line breaks.")
    color = pdf.sRGB_to_pdf(line["color"])
    # TextWriter embeds metric-compatible replacements for standard PDF fonts.
    if not tracking and not gap and name in pdf.Base14_fontnames and text.isascii():
        return partial(page.insert_text, (x, y), text, fontname=name, fontsize=size, color=color)
    writer = pdf.TextWriter(page.rect)
    if tracking or gap:
        for char, advance in zip(text, font.char_lengths(text, fontsize=size)):
            writer.append((x, y), char, font=font, fontsize=size)
            x += advance + tracking + (gap if char == " " else 0)
    else:
        writer.append((x, y), text, font=font, fontsize=size)
    return partial(writer.write_text, page, color=color)


def render(page):
    scale = min(3, 1800 / max(page.rect.width, page.rect.height))
    return page.get_pixmap(matrix=pdf.Matrix(scale, scale))


def apply(page, groups, changes):
    if any(page.annots(types=[pdf.PDF_ANNOT_REDACT])):
        raise ValueError("Resolve pending PDF redactions before editing.")
    protected = [link["from"] for link in page.get_links()]
    protected.extend(widget.rect for widget in page.widgets())
    writers = []
    areas = []
    strips = []
    for index, edit in changes.items():
        if not 0 <= index < len(groups):
            raise ValueError("Select an editable text block.")
        lines = groups[index]
        texts = edit["text"].split("\n")
        if len(texts) > len(lines):
            raise ValueError("Keep the original line count or use fewer lines.")
        right = max(line["bbox"][2] for line in lines)
        for i, line in enumerate(lines):
            text = texts[i] if i < len(texts) else ""
            if text == line["text"]:
                continue
            area = pdf.Rect(line["bbox"])
            area.x1 = right
            if any(area.intersects(rect) for rect in protected):
                raise ValueError("This text overlaps a link or form field.")
            if text.strip():
                writers.append(replacement(page, line, text, right, edit.get("substitute") is True))
            areas.append(area)
            # A thin strip through glyph interiors avoids deleting adjoining rows.
            x0, y0, x1, y1 = line["bbox"]
            mid = (y0 + y1) / 2
            strip = pdf.Rect(x0 + .1, mid - .1, x1 - .1, mid + .1)
            if any(strip.intersects(other["bbox"]) for group in groups for other in group if other is not line):
                raise ValueError("This line overlaps other PDF text.")
            strips.append(strip)
    if not areas:
        return
    before = render(page)
    for strip in strips:
        page.add_redact_annot(strip, fill=False, cross_out=False)
    if not page.apply_redactions(images=pdf.PDF_REDACT_IMAGE_NONE, graphics=pdf.PDF_REDACT_LINE_ART_NONE):
        raise ValueError("The original text could not be removed.")
    for word in page.get_text("words"):
        if any(area.intersects(word[:4]) for area in areas):
            raise ValueError("The replacement area contains other text.")
    for write in writers:
        if write() == 0:
            raise ValueError("The replacement does not fit on this page.")
    after = render(page)
    matrix = page.rect.torect(before.irect)
    for area in areas:
        box = ((area * matrix) + (-2, -2, 2, 2)).irect
        for image in (before, after):
            image.set_rect(box, (255, 255, 255))
    if before.digest != after.digest:
        raise ValueError("This edit would change content outside the selected lines.")


def process(doc, request):
    number, edits = request["page"], request["edits"]
    if doc.is_encrypted or not 1 <= len(doc) <= 500:
        raise ValueError("Select an unencrypted PDF with 1–500 pages.")
    if not isinstance(edits, list) or len(edits) > 500:
        raise ValueError("Provide at most 500 text changes.")
    pages = {}
    if number is not None:
        pages[number] = {}
    for edit in edits:
        if (not isinstance(edit, dict) or type(edit.get("page")) is not int
                or type(edit.get("block")) is not int or not isinstance(edit.get("text"), str)
                or len(edit["text"]) > 20000 or any(ord(c) < 32 and c != "\n" for c in edit["text"])):
            raise ValueError("Invalid PDF text change.")
        if number is not None and edit["page"] != number:
            raise ValueError("Preview one page at a time.")
        changes = pages.setdefault(edit["page"], {})
        if edit["block"] in changes:
            raise ValueError("Duplicate PDF text change.")
        changes[edit["block"]] = edit
    for n, changes in pages.items():
        if not 1 <= n <= len(doc):
            raise ValueError("Select a page in this PDF.")
        page = doc[n - 1]
        groups = [] if page.rotation else list(paragraphs(page))
        if changes:
            apply(page, groups, changes)
        if number is not None:
            return json.dumps({"width": page.rect.width, "height": page.rect.height,
                               "blocks": [describe(lines) for lines in groups],
                               "image": base64.b64encode(render(page).tobytes("png")).decode("ascii")
                               }, allow_nan=False).encode()
    if not pages:
        raise ValueError("Apply a text change before exporting.")
    return doc.tobytes(garbage=1, deflate=True)


def run(source, request):
    pdf.TOOLS.set_small_glyph_heights(True)
    try:
        with pdf.open(source) as document:
            if request is None:
                if not document.is_pdf or document.is_encrypted or not 1 <= len(document) <= 500:
                    raise ValueError("Select an unencrypted PDF with 1–500 pages.")
                return json.dumps({"pages": len(document)}).encode()
            return process(document, request)
    except ValueError as error:
        return json.dumps({"error": str(error)}).encode()


if __name__ == "__main__":
    sys.stdout.buffer.write(run("source.pdf", json.load(sys.stdin)))
