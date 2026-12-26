"""Turn an uploaded lease PDF into plain text."""
from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import DependencyError, PyPdfError

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 80
# A scanned page has no text layer, so a real lease with less than this is almost certainly a scan.
MIN_CHARS = 100


class ExtractError(Exception):
    """The PDF can't be used. `status` is the HTTP code to answer with."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def pdf_to_text(data: bytes) -> tuple[str, int]:
    """Return (text, page count), or raise ExtractError with a message a renter can act on."""
    if len(data) > MAX_BYTES:
        raise ExtractError(413, "PDF is larger than 10 MB")
    if not data.lstrip()[:5] == b"%PDF-":
        raise ExtractError(415, "That file is not a PDF")
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise ExtractError(422, "PDF is password protected")
        pages = len(reader.pages)
        if pages > MAX_PAGES:
            raise ExtractError(413, f"PDF has more than {MAX_PAGES} pages")
        text = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
    except ExtractError:
        raise
    except DependencyError as err:  # AES-encrypted files need an extra package
        raise ExtractError(422, "PDF is password protected") from err
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as err:
        # pypdf raises plain Python errors on some malformed files, not only its own.
        raise ExtractError(422, "Could not read that PDF; it may be damaged") from err
    if len(text) < MIN_CHARS:
        raise ExtractError(422, "No readable text in that PDF (it may be a scan)")
    return text, pages
