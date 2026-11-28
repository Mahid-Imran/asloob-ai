from pathlib import Path
import pymupdf


def extract_pdf_pages(pdf_path):
    pdf_path = Path(pdf_path)

    if not pdf_path.exists():
        raise FileNotFoundError(
            f"PDF not found: {pdf_path}"
        )

    document = pymupdf.open(pdf_path)

    pages = []

    for page_index in range(len(document)):

        page = document[page_index]

        # IMPORTANT FOR URDU:
        # sort=False preserves the logical RTL text order
        text = page.get_text(
            "text",
            sort=False
        )

        pages.append({
            "page_number": page_index + 1,
            "text": text
        })

    document.close()

    return pages