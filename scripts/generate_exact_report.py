import json

from src.exact_checker import (
    check_pdf_exact_plagiarism
)


PDF_PATH = (
    r"D:\Asloob\test_pdfs\mixed_test.pdf"
)

OUTPUT_PATH = (
    r"D:\Asloob\data\reports"
    r"\mixed_test_exact_report.json"
)


report = check_pdf_exact_plagiarism(
    PDF_PATH
)


with open(
    OUTPUT_PATH,
    "w",
    encoding="utf-8"
) as file:

    json.dump(
        report,
        file,
        ensure_ascii=False,
        indent=4
    )


print(
    "Report saved successfully:"
)

print(
    OUTPUT_PATH
)