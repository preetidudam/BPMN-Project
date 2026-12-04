"""
Document Text Extraction Service for BPMN Process Generation.

Extracts plain-text business process descriptions from uploaded PDF (.pdf)
and Microsoft Word (.docx) documents.
"""

import io
import os
from typing import Tuple
from fastapi import HTTPException, status
import pdfplumber
import docx


MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """
    Extracts text from all pages of a PDF document using pdfplumber.
    """
    extracted_pages = []
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page_idx, page in enumerate(pdf.pages):
                page_text = page.extract_text()
                if page_text and page_text.strip():
                    extracted_pages.append(page_text.strip())
    except Exception as e:
        raise ValueError(f"Failed to parse PDF document: {str(e)}")

    full_text = "\n\n".join(extracted_pages).strip()
    return full_text


def extract_text_from_docx(file_bytes: bytes) -> str:
    """
    Extracts text from all paragraphs and table cells of a DOCX document using python-docx.
    """
    try:
        doc = docx.Document(io.BytesIO(file_bytes))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]

        # Extract text from tables if any
        table_texts = []
        for table in doc.tables:
            for row in table.rows:
                row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_cells:
                    table_texts.append(" - ".join(row_cells))

        all_text_elements = paragraphs + table_texts
        return "\n".join(all_text_elements).strip()
    except Exception as e:
        raise ValueError(f"Failed to parse Word (.docx) document: {str(e)}")


def extract_process_text_from_file(
    filename: str,
    file_bytes: bytes,
    content_type: str = ""
) -> Tuple[str, str]:
    """
    Validates file size, determines type (.pdf or .docx), extracts readable text,
    and returns (extracted_text, file_type).
    """
    # 1. Check file size
    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of 5 MB (size: {len(file_bytes) / (1024 * 1024):.2f} MB)."
        )

    if len(file_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty (0 bytes)."
        )

    # 2. Determine file extension
    ext = os.path.splitext(filename.lower())[1]
    
    # 3. Extract text based on extension
    if ext == ".pdf" or "pdf" in content_type.lower():
        file_type = "pdf"
        try:
            text = extract_text_from_pdf(file_bytes)
        except ValueError as err:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(err)
            )
    elif ext in (".docx", ".doc") or "word" in content_type.lower() or "officedocument" in content_type.lower():
        file_type = "docx"
        try:
            text = extract_text_from_docx(file_bytes)
        except ValueError as err:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(err)
            )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Please upload a .pdf or .docx file."
        )

    # 4. Verify extracted text is readable and non-empty
    cleaned_text = text.strip()
    if not cleaned_text or len(cleaned_text) < 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded document contains no readable text. Please ensure the document is not an image-only scan or empty."
        )

    return cleaned_text, file_type
