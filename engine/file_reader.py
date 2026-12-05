import io
from pathlib import Path
from typing import Optional
try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None

try:
    from docx import Document
except ImportError:
    Document = None

try:
    import pypdf
except ImportError:
    pypdf = None

def extract_text_from_file(file_bytes: bytes, filename: str) -> str:
    """
    Extracts plain text from various file formats: .txt, .md, .pdf, .docx
    """
    ext = Path(filename).suffix.lower()

    if ext in ['.txt', '.md', '.markdown', '.rst', '.json', '.yaml', '.yml']:
        try:
            return file_bytes.decode('utf-8')
        except UnicodeDecodeError:
            return file_bytes.decode('latin-1', errors='ignore')

    elif ext == '.pdf':
        return _extract_from_pdf(file_bytes)

    elif ext in ['.docx', '.doc']:
        return _extract_from_docx(file_bytes)

    else:
        # Fallback decode
        try:
            return file_bytes.decode('utf-8', errors='ignore')
        except Exception:
            return ""

def _extract_from_pdf(file_bytes: bytes) -> str:
    # Try pymupdf first
    if pymupdf is not None:
        try:
            # PyMuPDF
            doc = pymupdf.open(stream=file_bytes, filetype="pdf")
            text_parts = []
            for page in doc:
                text_parts.append(page.get_text())
            return "\n\n".join(text_parts).strip()
        except Exception:
            pass

    # Try pypdf fallback
    if pypdf is not None:
        try:
            reader = pypdf.PdfReader(io.BytesIO(file_bytes))
            text_parts = []
            for page in reader.pages:
                t = page.extract_text()
                if t:
                    text_parts.append(t)
            return "\n\n".join(text_parts).strip()
        except Exception as e:
            raise ValueError(f"Failed to extract text from PDF: {e}")

    try:
        return file_bytes.decode('utf-8', errors='ignore')
    except Exception:
        return ""

def _extract_from_docx(file_bytes: bytes) -> str:
    if Document is not None:
        try:
            doc = Document(io.BytesIO(file_bytes))
            text_parts = [p.text for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                    if row_text:
                        text_parts.append(row_text)
            return "\n\n".join(text_parts).strip()
        except Exception as e:
            raise ValueError(f"Failed to extract text from DOCX: {e}")

    try:
        return file_bytes.decode('utf-8', errors='ignore')
    except Exception:
        return ""
