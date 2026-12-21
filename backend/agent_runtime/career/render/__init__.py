"""Exported résumés (docs/AGENT-PLATFORM.md §7.9): one column, plain text, nothing a hiring system trips over.

doc = document(ir, vault, texts=final.texts, hidden=final.hidden)
data = export_pdf(doc).data        # or export_docx
readback(data, "resume.pdf", doc)  # what a hiring system finds in it
"""

from .document import Document, Header, document
from .export import Exported, ExportFailed, export_docx, export_pdf, pages
from .readback import Readback, readback

__all__ = [
    "Document",
    "ExportFailed",
    "Exported",
    "Header",
    "Readback",
    "document",
    "export_docx",
    "export_pdf",
    "pages",
    "readback",
]
