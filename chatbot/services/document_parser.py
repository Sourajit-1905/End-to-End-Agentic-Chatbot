import io

from pypdf import PdfReader
from docx import Document


def extract_uploaded_file(uploaded_file):

    file_name = uploaded_file.name
    file_bytes = uploaded_file.getvalue()

    extension = file_name.lower().split(".")[-1]

    # --------------------------------------------------
    # PDF
    # --------------------------------------------------

    if extension == "pdf":

        reader = PdfReader(
            io.BytesIO(file_bytes)
        )

        pages = []

        for page_number, page in enumerate(
            reader.pages,
            start=1,
        ):

            page_text = page.extract_text() or ""

            if page_text.strip():

                pages.append(
                    f"[PAGE {page_number}]\n{page_text}"
                )

        extracted_text = "\n\n".join(pages)

    # --------------------------------------------------
    # TXT
    # --------------------------------------------------

    elif extension == "txt":

        extracted_text = file_bytes.decode(
            "utf-8-sig",
            errors="replace",
        )

    # --------------------------------------------------
    # DOCX
    # --------------------------------------------------

    elif extension == "docx":

        document = Document(
            io.BytesIO(file_bytes)
        )

        paragraphs = [
            paragraph.text
            for paragraph in document.paragraphs
            if paragraph.text.strip()
        ]

        tables = []

        for table in document.tables:

            for row in table.rows:

                tables.append(
                    " | ".join(
                        cell.text
                        for cell in row.cells
                    )
                )

        extracted_text = "\n".join(
            paragraphs + tables
        )

    else:
        raise ValueError(
            f"Unsupported file format: {extension}"
        )

    if not extracted_text.strip():
        raise ValueError(
            f"No readable text found in {file_name}"
        )

    return extracted_text