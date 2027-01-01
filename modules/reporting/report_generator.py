"""Creates the four-page PDF report. The dashboard calls create_report().

The small format_... functions are also used by the dashboard, so a number is
always rounded and worded in the same way on the screen and in the PDF.
"""
from datetime import datetime
from io import BytesIO
from xml.sax.saxutils import escape

import numpy as np
import rasterio
from PIL import Image as PILImage
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (BaseDocTemplate, Frame, Image, KeepTogether, PageBreak, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle)

from config.settings import (APP_TITLE, CHANGE_CLASS_IDS, CLASS_COLORS, CLASSES, LASTING_CLASS_IDS, LIMITATIONS,
                             NODATA_CLASS)
from modules.visualization.images import color_overlay, read_class_map, read_rgb_pair

TEST_TEXT = "TEST REPORT - NOT REAL RESULTS"
NOT_ANALYSED = "Not analysed"

MARGIN = 20 * mm
WIDTH = A4[0] - 2 * MARGIN
GREEN, INK, GREY, LINE, SOFT, RED = [
    HexColor(c) for c in ("#1f6f54", "#1c2421", "#5b6763", "#cfd9d4", "#eef5f1", "#b3261e")]

BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=10.5, leading=15, textColor=INK,
                      spaceAfter=6)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=9, leading=12, spaceAfter=0)
BOLD = ParagraphStyle("bold", parent=SMALL, fontName="Helvetica-Bold")
HEAD = ParagraphStyle("head", parent=BOLD, textColor=white)
NOTE = ParagraphStyle("note", parent=SMALL, textColor=GREY, spaceAfter=6)
TITLE = ParagraphStyle("title", parent=BODY, fontName="Helvetica-Bold", fontSize=24, leading=30,
                       textColor=GREEN, spaceAfter=2)
H1 = ParagraphStyle("h1", parent=TITLE, fontSize=16, leading=20, spaceBefore=6, spaceAfter=6)
H2 = ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=12, leading=15,
                    spaceBefore=8, spaceAfter=4)


# ---------------------------------------------------------------- shared with the dashboard
def hectares(value: float) -> str:
    """Two decimals for small numbers, so a small area does not show 0.0 ha."""
    return f"{value:,.2f} ha" if 0 < value < 1 else f"{value:,.1f} ha"


def format_area(result: dict, class_id: int) -> str:
    """A category that was not analysed must not look like 'no change found'."""
    if class_id in result["changes"]["skipped_categories"]:
        return NOT_ANALYSED
    return hectares(result['analysis']['area_ha'][class_id])


def list_totals(result: dict) -> list[tuple[str, str]]:
    """The three headline numbers as (label, text), added up from Member 4's areas."""
    analysis = result["analysis"]
    valid = sum(analysis["area_ha"].values())
    changed = sum(analysis["percent"][c] for c in LASTING_CLASS_IDS)
    return [("Valid area", hectares(valid)), ("Total changed", hectares(analysis['total_changed_ha'])),
            ("Share changed", f"{changed:.2f}%")]


def list_indicators(result: dict, context: dict) -> list[dict]:
    """Member 4's indicators, plus the yearly rate when we know both dates."""
    indicators = list(result["analysis"]["indicators"])
    if context["years"]:
        indicators.append({
            "name": "Average change per year", "unit": "ha per year",
            "value": result["analysis"]["total_changed_ha"] / context["years"],
            "explanation": f"Total changed area divided by {context['years']:.1f} years."})
    return indicators


def format_indicator(item: dict) -> tuple[str, str]:
    """Return (label, value) as text."""
    label = f"{item['name']} ({item['unit']})" if item["unit"] else item["name"]
    value = item["value"]
    return label, value if isinstance(value, str) else f"{value:,.2f}"


# ---------------------------------------------------------------- small helpers
def text(value, style=BODY) -> Paragraph:
    """A paragraph of plain text. Symbols the PDF font does not have become '?'."""
    printable = str(value).encode("cp1252", "replace").decode("cp1252")
    return Paragraph(escape(printable), style)


def table(rows: list[list], widths: list[float], header: bool = True, padding: float = 4) -> Table:
    """widths are shares of the page width, for example [0.3, 0.7]."""
    cells = []
    for r, row in enumerate(rows):
        styles = [HEAD] * len(row) if header and r == 0 else [BOLD] + [SMALL] * (len(row) - 1)
        cells.append([text(value, style) for value, style in zip(row, styles)])
    result = Table(cells, colWidths=[WIDTH * w for w in widths], repeatRows=1 if header else 0)
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE),
             ("TOPPADDING", (0, 0), (-1, -1), padding), ("BOTTOMPADDING", (0, 0), (-1, -1), padding + 1)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), GREEN))
    result.setStyle(TableStyle(style))
    return result


def picture(array: np.ndarray, max_width: float, max_height: float) -> Image:
    buffer = BytesIO()
    PILImage.fromarray(array).save(buffer, format="PNG")
    buffer.seek(0)
    height, width = array.shape[:2]
    scale = min(max_width / width, max_height / height)
    return Image(buffer, width * scale, height * scale)


def is_test(result: dict, context: dict) -> bool:
    """True if any part of the result is practice data or placeholder output."""
    return bool(context["is_practice"] or result["placeholders"])


# ---------------------------------------------------------------- the four pages
def summary_sentences(result: dict) -> list[str]:
    """Findings taken only from the numbers. They never guess a cause."""
    analysis, skipped = result["analysis"], result["changes"]["skipped_categories"]
    areas = {c: analysis["area_ha"][c] for c in LASTING_CLASS_IDS if c not in skipped}
    largest = max(areas.values(), default=0)
    if not areas:
        sentences = ["No change category could be analysed."]
    elif largest == 0:
        sentences = ["No change was detected in the categories that were analysed."]
    else:
        sentences = [f"The analysis found {hectares(analysis['total_changed_ha'])} of changed land."]
        top = [c for c in areas if areas[c] == largest]
        names = ", ".join(CLASSES[c] for c in top)
        if len(top) == 1:
            sentences.append(f"The largest change was {names}, at {format_area(result, top[0])}.")
        else:
            sentences.append(f"These changes were equally large, at {format_area(result, top[0])} "
                             f"each: {names}.")
    if 3 not in skipped and analysis["area_ha"][3] > 0:
        sentences.append(f"On {format_area(result, 3)} in or beside farmland, the change is probably crops "
                         "at a different stage. That is normal between seasons, so it is not counted.")
    if skipped:
        sentences.append("Not analysed: " + ", ".join(CLASSES[c] for c in skipped) + ".")
    validation = analysis["validation"]
    sentences.append("The accuracy of this result has not been measured." if validation is None else
                     f"Overall accuracy was {validation['overall_accuracy']:.1%}, measured with "
                     f"{validation['sample_count']} labelled points.")
    return sentences


def page_summary(result: dict, context: dict) -> list:
    parts = [text("Land Change Report", TITLE), text(context["area_name"], H2), Spacer(1, 4)]
    if context["is_practice"]:
        parts.append(text("Practice data: the images are a drawn pattern, not satellite images.", BOLD))
    if result["placeholders"]:
        parts.append(text("Temporary placeholders were used for: "
                          f"{', '.join(result['placeholders'])}. Their output is not real.", BOLD))

    big = ParagraphStyle("big", parent=TITLE, fontSize=26, leading=32, spaceAfter=0)
    box = Table([[text("Total changed area", SMALL)],
                 [text(hectares(result['analysis']['total_changed_ha']), big)]], colWidths=[WIDTH])
    box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SOFT), ("LEFTPADDING", (0, 0), (-1, -1), 12),
                             ("TOPPADDING", (0, 0), (-1, 0), 9), ("BOTTOMPADDING", (0, 1), (-1, 1), 12)]))
    parts += [Spacer(1, 8), box, text("Main findings", H1)]
    parts += [text(sentence) for sentence in summary_sentences(result)]
    parts += [
        text("About this analysis", H1),
        table([["Area", context["area_name"]],
               ["Earlier image", context["before_label"]],
               ["Later image", context["after_label"]],
               ["Satellite source", context["source"]],
               ["Coordinate system (CRS)", result["prepared"]["crs"]],
               ["Report created", f"{datetime.now():%d %b %Y, %H:%M}"]], [0.3, 0.7], header=False),
    ]
    return parts


def page_images(result: dict, context: dict) -> list:
    class_map = read_class_map(result["changes"]["change_map_path"])
    parts = [text("Images and change map", H1)]
    try:
        before, after = read_rgb_pair(result["prepared"]["before_path"], result["prepared"]["after_path"])
    except ValueError as error:  # a colour band is missing: the map alone is still useful
        parts.append(text(error))
        after = np.full((*class_map.shape, 3), 235, dtype="uint8")
    else:
        half = WIDTH / 2 - 6
        pair = Table([[picture(before, half, 85 * mm), picture(after, half, 85 * mm)],
                      [text(f"Before: {context['before_label']}", SMALL),
                       text(f"After: {context['after_label']}", SMALL)]], colWidths=[WIDTH / 2] * 2)
        pair.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        parts.append(pair)

    # Colours are drawn over a grey copy of the later image, so they stand out.
    # The grey is never close to white, because white means "no data" here.
    grey = after.mean(axis=2, keepdims=True) * 0.35 + 110
    overlay = color_overlay(class_map, CHANGE_CLASS_IDS)
    alpha = overlay[..., 3:] / 255
    blended = (grey * (1 - alpha) + overlay[..., :3] * alpha).astype("uint8")
    blended[class_map == NODATA_CLASS] = 255

    legend, x = Drawing(WIDTH, 16), 0
    for name, color in [(CLASSES[c], CLASS_COLORS[c]) for c in CHANGE_CLASS_IDS] + [("No data", "#ffffff")]:
        legend.add(Rect(x, 4, 9, 9, fillColor=HexColor(color), strokeColor=GREY, strokeWidth=0.4))
        legend.add(String(x + 13, 5, name, fontName="Helvetica", fontSize=8.5, fillColor=INK))
        x += 13 + stringWidth(name, "Helvetica", 8.5) + 12
    with rasterio.open(result["changes"]["change_map_path"]) as src:
        width_km = (src.bounds.right - src.bounds.left) / 1000
        height_km = (src.bounds.top - src.bounds.bottom) / 1000
    parts += [text("Land transformation map", H2), picture(blended, WIDTH, 98 * mm), Spacer(1, 4), legend,
              text(f"The area shown is {width_km:.2f} km wide and {height_km:.2f} km high. "
                   "Grey land had no detected change. White means no data.", NOTE)]
    return parts


def area_chart(result: dict) -> Drawing:
    areas = result["analysis"]["area_ha"]
    skipped = result["changes"]["skipped_categories"]
    largest = max((areas[c] for c in CHANGE_CLASS_IDS if c not in skipped), default=0) or 1
    row, label_width, bar_space = 24, 105, WIDTH - 105 - 75
    chart = Drawing(WIDTH, row * len(CHANGE_CLASS_IDS))
    for i, class_id in enumerate(CHANGE_CLASS_IDS):
        y = row * (len(CHANGE_CLASS_IDS) - 1 - i) + 4
        length = 0 if class_id in skipped else bar_space * areas[class_id] / largest
        chart.add(String(0, y + 5, CLASSES[class_id], fontName="Helvetica", fontSize=9, fillColor=INK))
        chart.add(Rect(label_width, y, length, 15, fillColor=HexColor(CLASS_COLORS[class_id]), strokeColor=None))
        chart.add(String(label_width + length + 5, y + 5, format_area(result, class_id),
                         fontName="Helvetica", fontSize=9, fillColor=INK))
    return chart


def page_results(result: dict, context: dict) -> list:
    analysis = result["analysis"]
    rows = [["Category", "Area", "Share of valid area", "Pixels"]]
    for class_id in CHANGE_CLASS_IDS:
        area = format_area(result, class_id)
        rows.append([CLASSES[class_id], area] + (["-", "-"] if area == NOT_ANALYSED else [
            f"{analysis['percent'][class_id]:.2f}%", str(analysis["pixel_counts"][class_id])]))
    rows += [[label, value, "", ""] for label, value in list_totals(result)]

    indicators = [["Indicator", "Value", "How it is calculated"]]
    for item in list_indicators(result, context):
        indicators.append([*format_indicator(item), item["explanation"]])
    return [text("Results", H1), text("Changed area", H2), table(rows, [0.34, 0.22, 0.24, 0.20]),
            Spacer(1, 12), area_chart(result),
            text("Environmental impact indicators", H2), table(indicators, [0.36, 0.16, 0.48]),
            Spacer(1, 4), text("Indicators are estimates from land change, not field measurements.", NOTE)]


def accuracy_parts(validation: dict | None) -> list:
    if validation is None:
        return [text("Not validated. No accuracy was measured for this result.", BOLD), Spacer(1, 4)]
    scores = [["Category", "Precision", "Recall", "F1", "Points"]]
    for label in validation["labels"]:
        values = validation["per_class"].get(label, {})
        scores.append([CLASSES[label]] + [
            "None" if values.get(key) is None else f"{values[key]:.2f}" for key in ("precision", "recall", "f1")
        ] + [values.get("support", "None")])
    names = [CLASSES[label] for label in validation["labels"]]
    matrix = [["True category"] + names] + [
        [name] + row for name, row in zip(names, validation["confusion_matrix"])]
    column = 0.79 / len(names)
    return [text(f"Overall accuracy: {validation['overall_accuracy']:.1%} "
                 f"({validation['sample_count']} labelled points)", BOLD), Spacer(1, 4),
            table(scores, [0.36, 0.16, 0.16, 0.16, 0.16], padding=1.5),
            text("Confusion matrix (columns are our result)", H2),
            table(matrix, [0.21] + [column] * len(names), padding=1.5)]


def page_trust(result: dict, context: dict) -> list:
    prepared, changes = result["prepared"], result["changes"]
    thresholds = ", ".join(f"{name} = {value}" for name, value in changes["thresholds"].items())
    rows = [["Method", changes["method"]],
            ["Thresholds", thresholds or "None reported"],
            ["Usable pixels on both dates", f"{100 * prepared['valid_pixels'] / prepared['total_pixels']:.1f}%"],
            ["Uncertain pixels", f"{changes['uncertain_pixels']:,} (changed, but the category was unclear)"],
            ["Bands used", ", ".join(prepared["bands"])]]
    if prepared["missing_bands"]:
        rows.append(["Missing bands", ", ".join(prepared["missing_bands"])])
    for name, details in context["metadata"].items():
        # The most useful image details, if Member 2's file has them.
        labels = {"dataset": "dataset", "scene_count": "scenes combined",
                  "max_cloud_percent": "maximum scene cloud %", "valid_percent": "valid pixels %"}
        found = [f"{label}: {details[key]}" for key, label in labels.items() if key in details]
        if found:
            rows.append([f"{name} image", "; ".join(found)])

    # dict.fromkeys removes repeated messages but keeps their order.
    notes = list(dict.fromkeys(result["warnings"] + result["analysis"]["limitations"] + LIMITATIONS))
    return [text("Accuracy, method and limitations", H1), text("Accuracy", H2),
            *accuracy_parts(result["analysis"]["validation"]),
            KeepTogether([text("Method and data quality", H2), table(rows, [0.3, 0.7], header=False)]),
            text("Warnings and limitations", H2),
            *[text(f"\u2022 {note}", ParagraphStyle("item", parent=SMALL, leftIndent=10, firstLineIndent=-8,
                                                   spaceAfter=3)) for note in notes]]


# ---------------------------------------------------------------- putting it together
def create_report(result: dict, context: dict) -> bytes:
    """Return the PDF as bytes. Refuses to run without a complete analysis."""
    if result["analysis"] is None:
        raise ValueError("No report: the area analysis failed, so a report would be misleading.")
    test = is_test(result, context)

    def decorate(canvas, document):
        """Runs after each page is filled, so the watermark lies on top of pictures."""
        canvas.saveState()
        canvas.setFont("Helvetica", 8.5)
        canvas.setFillColor(GREY)
        canvas.drawString(MARGIN, 11 * mm, f"{APP_TITLE} land change report")
        canvas.drawRightString(A4[0] - MARGIN, 11 * mm, f"Page {document.page}")
        if test:
            canvas.setFillColor(RED)
            canvas.setFont("Helvetica-Bold", 10)
            canvas.drawCentredString(A4[0] / 2, A4[1] - 12 * mm, TEST_TEXT)
            canvas.translate(A4[0] / 2, A4[1] / 2)
            canvas.rotate(52)
            canvas.setFillColor(Color(0.7, 0.15, 0.12, alpha=0.13))
            canvas.setFont("Helvetica-Bold", 40)
            canvas.drawCentredString(0, 0, TEST_TEXT)
        canvas.restoreState()

    buffer = BytesIO()
    document = BaseDocTemplate(buffer, pagesize=A4, title=f"{APP_TITLE} land change report", author=APP_TITLE)
    frame = Frame(MARGIN, 18 * mm, WIDTH, A4[1] - 36 * mm, leftPadding=0, rightPadding=0)
    document.addPageTemplates(PageTemplate(frames=[frame], onPageEnd=decorate))
    document.build([*page_summary(result, context), PageBreak(), *page_images(result, context), PageBreak(),
                    *page_results(result, context), PageBreak(), *page_trust(result, context)])
    return buffer.getvalue()
