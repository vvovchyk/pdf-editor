import io
import json
import math
from contextlib import ExitStack

import pymupdf
from PIL import Image, ImageDraw
from werkzeug.datastructures import FileStorage

from services.pdf_tools import PdfToolError, open_pdf

MAX_BYTES = 25 * 1024 * 1024
MAX_PAGES = 50
MAX_PAGE_PIXELS = 5_000_000
MAX_TOTAL_PIXELS = 50_000_000
SCALE = 2


def open_redaction_pdf(upload, stack):
    if not upload or not upload.filename:
        raise PdfToolError("Choose a PDF file.")
    data = upload.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise PdfToolError("The PDF must be no larger than 25 MB.")
    source = open_pdf(FileStorage(stream=io.BytesIO(data), filename=upload.filename), stack)
    if source.page_count > MAX_PAGES:
        raise PdfToolError("The PDF can contain at most 50 pages.")
    total = 0
    for page in source:
        rect = page.rect
        if not math.isfinite(rect.width) or not math.isfinite(rect.height) or rect.width <= 0 or rect.height <= 0:
            raise PdfToolError("The PDF contains an invalid page size.")
        pixels = (math.ceil(rect.width * SCALE) + 1) * (math.ceil(rect.height * SCALE) + 1)
        if pixels > MAX_PAGE_PIXELS:
            raise PdfToolError("A PDF page is too large to process.")
        total += pixels
        if total > MAX_TOTAL_PIXELS:
            raise PdfToolError("The PDF is too large to render.")
    return source


def preview_page(upload, page_number):
    with ExitStack() as stack:
        source = open_redaction_pdf(upload, stack)
        if not isinstance(page_number, int) or not 1 <= page_number <= source.page_count:
            raise PdfToolError("Choose a valid page.")
        image = source[page_number - 1].get_pixmap(colorspace=pymupdf.csRGB, alpha=False)
        return image.tobytes("png"), source.page_count


def parse_regions(value, page_count):
    if len(value) > 100_000:
        raise PdfToolError("The marked areas are invalid.")
    try:
        regions = json.loads(value)
    except (ValueError, TypeError):
        raise PdfToolError("The marked areas are invalid.") from None
    if not isinstance(regions, list) or not 1 <= len(regions) <= 1000:
        raise PdfToolError("Mark at least one area to redact.")
    validated = []
    for region in regions:
        if not isinstance(region, dict) or set(region) != {"page", "x0", "y0", "x1", "y1"}:
            raise PdfToolError("The marked areas are invalid.")
        page = region["page"]
        coords = [region[key] for key in ("x0", "y0", "x1", "y1")]
        if type(page) is not int or not 1 <= page <= page_count:
            raise PdfToolError("The marked areas are invalid.")
        if any(type(number) not in (int, float) or not math.isfinite(number) or not 0 <= number <= 1 for number in coords):
            raise PdfToolError("The marked areas are invalid.")
        x0, y0, x1, y1 = coords
        if x1 <= x0 or y1 <= y0:
            raise PdfToolError("The marked areas are invalid.")
        validated.append((page, x0, y0, x1, y1))
    return validated


def redact_pdf(upload, regions_json):
    with ExitStack() as stack:
        source = open_redaction_pdf(upload, stack)
        regions = parse_regions(regions_json, source.page_count)
        output = stack.enter_context(pymupdf.open())
        for number, page in enumerate(source, 1):
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(SCALE, SCALE), colorspace=pymupdf.csRGB, alpha=False)
            image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            draw = ImageDraw.Draw(image)
            for selected_page, x0, y0, x1, y1 in regions:
                if selected_page == number:
                    bounds = (
                        max(0, math.floor(x0 * image.width) - 2),
                        max(0, math.floor(y0 * image.height) - 2),
                        min(image.width - 1, math.ceil(x1 * image.width) + 2),
                        min(image.height - 1, math.ceil(y1 * image.height) + 2),
                    )
                    draw.rectangle(bounds, fill="black")
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            new_page = output.new_page(width=page.rect.width, height=page.rect.height)
            new_page.insert_image(new_page.rect, stream=buffer.getvalue())
        return output.tobytes(garbage=4, deflate=True)
