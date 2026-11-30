import os
import io
import csv
from typing import List, Dict, Any, Tuple
from app.core.logging import logger

class ParsedPage:
    def __init__(self, page_number: int, text: str, tables: List[List[List[str]]] = None):
        self.page_number = page_number
        self.text = text
        self.tables = tables or []

class DocumentParser:
    """Multi-format institutional document extractor with page and table preservation."""

    @staticmethod
    def parse(file_path: str, file_type: str) -> List[ParsedPage]:
        ext = file_type.lower().replace(".", "")
        if ext == "pdf":
            return DocumentParser._parse_pdf(file_path)
        elif ext in ["docx", "doc"]:
            return DocumentParser._parse_docx(file_path)
        elif ext in ["xlsx", "xls"]:
            return DocumentParser._parse_xlsx(file_path)
        elif ext == "csv":
            return DocumentParser._parse_csv(file_path)
        elif ext in ["txt", "md"]:
            return DocumentParser._parse_text(file_path)
        else:
            # Fallback to plain text read
            return DocumentParser._parse_text(file_path)

    @staticmethod
    def _parse_pdf(file_path: str) -> List[ParsedPage]:
        import fitz  # PyMuPDF
        pages = []
        try:
            doc = fitz.open(file_path)
            for page_idx in range(len(doc)):
                page = doc[page_idx]
                text = page.get_text("text").strip()
                # If page has minimal text, it might be scanned
                if len(text) < 30 and len(page.get_images()) > 0:
                    # Note potential scanned image
                    text += f"\n[Scanned page image content detected on page {page_idx + 1}]"
                pages.append(ParsedPage(page_number=page_idx + 1, text=text))
            doc.close()
        except Exception as e:
            logger.error(f"Error parsing PDF {file_path}: {e}")
            raise
        return pages

    @staticmethod
    def _parse_docx(file_path: str) -> List[ParsedPage]:
        import docx
        doc = docx.Document(file_path)
        paragraphs_text = []
        for p in doc.paragraphs:
            if p.text.strip():
                paragraphs_text.append(p.text.strip())
        
        # Include tables
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join([cell.text.strip() for cell in row.cells if cell.text.strip()])
                if row_text:
                    paragraphs_text.append(f"| {row_text} |")

        full_text = "\n\n".join(paragraphs_text)
        # Approximate 500 words per page
        chunks = full_text.split("\n\n")
        pages = []
        current_page_text = []
        current_word_count = 0
        page_num = 1

        for block in chunks:
            words = len(block.split())
            current_page_text.append(block)
            current_word_count += words
            if current_word_count > 400:
                pages.append(ParsedPage(page_number=page_num, text="\n\n".join(current_page_text)))
                page_num += 1
                current_page_text = []
                current_word_count = 0

        if current_page_text:
            pages.append(ParsedPage(page_number=page_num, text="\n\n".join(current_page_text)))

        return pages if pages else [ParsedPage(page_number=1, text="")]

    @staticmethod
    def _parse_xlsx(file_path: str) -> List[ParsedPage]:
        import openpyxl
        wb = openpyxl.load_workbook(file_path, data_only=True)
        pages = []
        for idx, sheet_name in enumerate(wb.sheetnames):
            ws = wb[sheet_name]
            lines = [f"### Sheet: {sheet_name}"]
            for row in ws.iter_rows(values_only=True):
                non_empty = [str(val).strip() for val in row if val is not None]
                if non_empty:
                    lines.append(" | ".join(non_empty))
            sheet_text = "\n".join(lines)
            pages.append(ParsedPage(page_number=idx + 1, text=sheet_text))
        return pages

    @staticmethod
    def _parse_csv(file_path: str) -> List[ParsedPage]:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            reader = csv.reader(f)
            lines = []
            for row in reader:
                if row:
                    lines.append(" | ".join([col.strip() for col in row if col.strip()]))
            return [ParsedPage(page_number=1, text="\n".join(lines))]

    @staticmethod
    def _parse_text(file_path: str) -> List[ParsedPage]:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
            return [ParsedPage(page_number=1, text=content)]
