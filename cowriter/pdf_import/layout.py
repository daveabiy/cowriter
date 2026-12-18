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


def text_groups(page):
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
                if group:
                    prev = group[-1]
                    step = span["origin"][1] - prev["origin"][1]
                    short_end = (prev["text"].rstrip().endswith((".", "!", "?", ":"))
                                 and prev["bbox"][2] + span["size"] < span["bbox"][2])
                    if current != style or not 0 < step <= 1.6 * span["size"] or short_end:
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


def paragraphs(page):
    """Join aligned continuations even when the producer split each line into a block."""
    current = []
    for group in text_groups(page):
        if current:
            last, first = current[-1], group[0]
            size = first["size"]
            step = first["origin"][1] - last["origin"][1]
            aligned = abs(first["origin"][0] - last["origin"][0]) <= size * .5
            same_style = all(first[key] == last[key] for key in ("font", "size", "color", "flags"))
            if not (aligned and same_style and size <= step <= 1.6 * size
                    and not last["text"].rstrip().endswith((".", "!", "?", ":"))):
                yield current
                current = []
        current.extend(group)
    if current:
        yield current


def describe(lines):
    first = lines[0]
    bounds = pdf.Rect(first["bbox"])
    for line in lines[1:]:
        bounds |= pdf.Rect(line["bbox"])
    return {"text": "\n".join(line["text"] for line in lines), "bounds": list(bounds),
            "font": first["font"], "size": first["size"], "color": f'#{first["color"]:06x}',
            "bold": bool(first["flags"] & pdf.TEXT_FONT_BOLD),
            "italic": bool(first["flags"] & pdf.TEXT_FONT_ITALIC),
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


def resolve_font(page, line, text, choice):
    if choice in ("auto", "original"):
        font = original_font(page, line["font"], text)
        if choice == "original":
            if not font:
                raise ValueError("Original font or glyphs unavailable. Choose Automatic or another font.")
            return line["font"], font
        if font and not (font.is_bold or font.is_italic or line["flags"] & (pdf.TEXT_FONT_BOLD | pdf.TEXT_FONT_ITALIC)):
            return line["font"], font
        name = "Helvetica"
    else:
        name = choice
    font = pdf.Font(name)
    if not all(font.has_glyph(ord(char)) for char in text):
        raise ValueError(f"{name} lacks glyphs for this text. Choose another font.")
    return name, font


def text_width(font, line, text):
    return (font.text_length(text, fontsize=line["size"]) + line["tracking"] * (len(text) - 1)
            + line["word_gap"] * text[:-1].count(" "))


def replacement(page, line, text, face):
    name, font = face
    x, y = line["origin"]
    size = line["size"]
    tracking, gap = line["tracking"], line["word_gap"]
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


def artwork(page):
    for kind, box in page.get_bboxlog():
        if kind in ("fill-image", "fill-shade"):
            yield pdf.Rect(box)
    for path in page.get_drawings():
        padding = (path.get("width") or 1) / 2
        rect = path["rect"] + (-padding, -padding, padding, padding)
        # A plain rectangle may be a paragraph background or table cell.
        # Keep its edges as barriers rather than blocking its entire interior.
        if len(path["items"]) == 1 and path["items"][0][0] == "re":
            x, y, right, bottom = rect
            for edge in (x, right):
                yield pdf.Rect(edge - padding, y, edge + padding, bottom)
            for edge in (y, bottom):
                yield pdf.Rect(x, edge - padding, right, edge + padding)
        elif len(path["items"]) == 1 and path["items"][0][0] == "qu" and path["type"] == "s":
            quad = path["items"][0][1]
            corners = (quad.ul, quad.ur, quad.lr, quad.ll, quad.ul)
            for a, b in zip(corners, corners[1:]):
                yield pdf.Rect(min(a.x, b.x) - padding, min(a.y, b.y) - padding,
                               max(a.x, b.x) + padding, max(a.y, b.y) + padding)
        else:
            yield rect


def available_space(page, lines, obstacles):
    box = pdf.Rect(describe(lines)["bounds"])
    right = max(box.x1, page.rect.x1 - min(36, box.x0))
    bottom = max(box.y1, page.rect.y1 - 36)
    for rect in obstacles:
        if rect.y1 <= box.y0 or rect.x1 <= box.x0:
            continue
        if rect.y0 < box.y1:
            if rect.x0 >= box.x1:
                right = min(right, rect.x0 - 3)
            elif rect.intersects(box):
                return box.x1, box.y1
    for rect in obstacles:
        if rect.x0 < right and rect.x1 > box.x0 and rect.y0 >= box.y1:
            bottom = min(bottom, rect.y0 - 3)
    return max(right, box.x1), max(bottom, box.y1)


def wrap_lines(text, rows, right, font):
    result = []
    for paragraph in text.split("\n"):
        if len(result) >= len(rows):
            return None
        row = rows[len(result)]
        value = ""
        for word in paragraph.split(" "):
            candidate = value + " " + word if value else word
            if row["origin"][0] + text_width(font, row, candidate) <= right + .5:
                value = candidate
                continue
            if not value or len(result) + 1 >= len(rows):
                return None
            result.append(value)
            row = rows[len(result)]
            if row["origin"][0] + text_width(font, row, word) > right + .5:
                return None
            value = word
        result.append(value)
    return result


def smart_fit(page, lines, edit, obstacles):
    text = edit["text"]
    face = resolve_font(page, lines[0], text.replace("\n", " "), edit.get("font", "auto"))
    size = lines[0]["size"]
    right, bottom = available_space(page, lines, obstacles)
    original_right = max(line["bbox"][2] for line in lines)
    steps = [b["origin"][1] - a["origin"][1] for a, b in zip(lines, lines[1:])]
    step = median(steps) if steps else 1.25 * size
    last = lines[-1]
    slots = list(lines)
    if step > 0:
        extra = min(500, int((bottom - last["bbox"][3]) / step))
        for i in range(1, extra + 1):
            offset = i * step
            x, y = last["origin"]
            slots.append(dict(last, origin=(x, y + offset),
                              bbox=pdf.Rect(last["bbox"]) + (0, offset, 0, offset)))
    attempts = [(original_right, len(lines), 1, False), (right, len(lines), 1, False),
                (right, len(slots), 1, False), (right, len(slots), 1, True)]
    if edit.get("shrink") is True:
        attempts.extend((right, len(slots), scale, True) for scale in (.98, .96, .94, .92, .90))
    for edge, count, scale, tighten in attempts:
        rows = [dict(line, size=size * scale,
                     tracking=max(-size * .02, line["tracking"] - size * .015) if tighten else line["tracking"])
                for line in slots[:count]]
        values = wrap_lines(text, rows, edge, face[1])
        if values is not None:
            return rows[:len(values)], values, face, tighten
    raise ValueError("Text exceeds the available width or height. Shorten it, break long words, "
                     "or allow a smaller font. Nearby content will not be moved.")


def render(page):
    scale = min(3, 1800 / max(page.rect.width, page.rect.height))
    return page.get_pixmap(matrix=pdf.Matrix(scale, scale))


def apply(page, groups, changes):
    if any(page.annots(types=[pdf.PDF_ANNOT_REDACT])):
        raise ValueError("Resolve pending PDF redactions before editing.")
    protected = [link["from"] for link in page.get_links()]
    protected.extend(widget.rect for widget in page.widgets())
    obstacles = list(protected)
    obstacles.extend(annot.rect for annot in page.annots())
    obstacles.extend(artwork(page))
    writers = []
    areas = []
    strips = []
    fits = {}
    for index, edit in sorted(changes.items()):
        if not 0 <= index < len(groups):
            raise ValueError("Select an editable text block.")
        lines = groups[index]
        if edit["text"].strip():
            others = [pdf.Rect(line["bbox"]) for group in groups if group is not lines for line in group]
            barriers = obstacles + others + areas
            rows, texts, face, tightened = smart_fit(page, lines, edit, barriers)
            bounds = pdf.Rect(describe(lines)["bounds"])
            for row, value in zip(rows, texts):
                if not value.strip():
                    continue
                area = pdf.Rect(row["bbox"])
                area.x1 = row["origin"][0] + text_width(face[1], row, value)
                if any(area.intersects(rect) for rect in barriers):
                    raise ValueError("Smart Fit would overlap other content. Try shorter text or another font.")
                writers.append(replacement(page, row, value, face))
                areas.append(area)
                bounds |= area
            fits[index] = {"bounds": list(bounds), "lines": len(texts), "size": rows[0]["size"],
                           "font": face[0], "tightened": tightened}
        for line in lines:
            area = pdf.Rect(line["bbox"])
            if any(area.intersects(rect) for rect in protected):
                raise ValueError("This text overlaps a link or form field.")
            areas.append(area)
            # A thin strip through glyph interiors avoids deleting adjoining rows.
            x0, y0, x1, y1 = line["bbox"]
            mid = (y0 + y1) / 2
            strip = pdf.Rect(x0 + .1, mid - .1, x1 - .1, mid + .1)
            if any(strip.intersects(other["bbox"]) for group in groups for other in group if other is not line):
                raise ValueError("This line overlaps other PDF text.")
            strips.append(strip)
    if not areas:
        return fits
    before = render(page)
    for strip in strips:
        page.add_redact_annot(strip, fill=False, cross_out=False)
    if not page.apply_redactions(images=pdf.PDF_REDACT_IMAGE_NONE, graphics=pdf.PDF_REDACT_LINE_ART_NONE):
        raise ValueError("The original text could not be removed.")
    for x0, y0, x1, y1, *_ in page.get_text("words"):
        if any(area.y0 < y1 and y0 < area.y1 and area.intersects((x0, y0, x1, y1)) for area in areas):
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
    return fits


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
                or edit.get("mode", "smart") != "smart"
                or type(edit.get("block")) is not int or not isinstance(edit.get("text"), str)
                or len(edit["text"]) > 20000 or any(ord(c) < 32 and c != "\n" for c in edit["text"])):
            raise ValueError("Invalid PDF text change.")
        choice = edit.get("font", "auto")
        if choice not in ("auto", "original") and (
                choice not in pdf.Base14_fontnames or choice in ("Symbol", "ZapfDingbats")):
            raise ValueError("Choose a supported PDF font and style.")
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
        fits = apply(page, groups, changes) if changes else {}
        if number is not None:
            return json.dumps({"width": page.rect.width, "height": page.rect.height,
                               "blocks": [describe(lines) for lines in groups], "fits": fits,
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
