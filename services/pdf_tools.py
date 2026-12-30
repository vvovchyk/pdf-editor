import io
import re
import zipfile
from contextlib import ExitStack

import pymupdf

MAX_FILES = 20
MAX_PAGES = 100


class PdfToolError(ValueError):
    pass


def open_pdf(upload, stack):
    if not upload or not upload.filename:
        raise PdfToolError("Choose a PDF file.")
    try:
        document = stack.enter_context(pymupdf.open(stream=upload.read(), filetype="pdf"))
    except (pymupdf.FileDataError, pymupdf.EmptyFileError):
        raise PdfToolError("The uploaded file is not a valid PDF.") from None
    if not document.is_pdf:
        raise PdfToolError("The uploaded file is not a valid PDF.")
    if document.needs_pass:
        raise PdfToolError("Password-protected PDFs are not supported.")
    if not document.page_count:
        raise PdfToolError("The uploaded PDF has no pages.")
    return document


def merge_pdfs(uploads):
    if not 2 <= len(uploads) <= MAX_FILES:
        raise PdfToolError("Choose between 2 and 20 PDF files.")
    with ExitStack() as stack:
        documents = [open_pdf(upload, stack) for upload in uploads]
        if sum(document.page_count for document in documents) > MAX_PAGES:
            raise PdfToolError("The PDFs can contain at most 100 pages in total.")
        output = stack.enter_context(pymupdf.open())
        for document in documents:
            output.insert_pdf(document)
        return output.tobytes()


def parse_ranges(value, page_count):
    if len(value) > 1000:
        raise PdfToolError("Enter pages or ranges such as 1, 3-5.")
    groups = []
    seen = set()
    for part in value.split(","):
        match = re.fullmatch(r"\s*([0-9]+)\s*(?:-\s*([0-9]+)\s*)?", part)
        if not match:
            raise PdfToolError("Enter pages or ranges such as 1, 3-5.")
        first = int(match.group(1))
        last = int(match.group(2) or first)
        if first < 1 or last < first or last > page_count:
            raise PdfToolError("A page range is outside the PDF.")
        pages = list(range(first - 1, last))
        if seen.intersection(pages):
            raise PdfToolError("Page ranges must not overlap.")
        seen.update(pages)
        groups.append(pages)
    return groups


def split_pdf(upload, ranges, output_mode):
    if output_mode not in ("combined", "separate"):
        raise PdfToolError("Choose an output format.")
    with ExitStack() as stack:
        source = open_pdf(upload, stack)
        if source.page_count > MAX_PAGES:
            raise PdfToolError("The PDF can contain at most 100 pages.")
        groups = parse_ranges(ranges, source.page_count)

        def make_pdf(selected_groups):
            with pymupdf.open() as output:
                for group in selected_groups:
                    output.insert_pdf(source, from_page=group[0], to_page=group[-1])
                return output.tobytes()

        if output_mode == "combined":
            return make_pdf(groups), "application/pdf", "selected-pages.pdf"
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for index, group in enumerate(groups, 1):
                archive.writestr(f"part-{index}.pdf", make_pdf([group]))
        return buffer.getvalue(), "application/zip", "split-pdf.zip"
