from src.pdf_extractor import extract_pdf_pages


PDF_PATH = (
    r"D:\Asloob\test_pdfs\test_urdu.pdf"
)


pages = extract_pdf_pages(PDF_PATH)

print("Total pages:", len(pages))


for page in pages:

    print("\n" + "=" * 100)

    print(
        "PAGE:",
        page["page_number"]
    )

    print("=" * 100)

    print(page["text"])


    output_path = (
    r"D:\Asloob\data\processed"
    r"\extracted_test.txt"
)

with open(
    output_path,
    "w",
    encoding="utf-8"
) as file:

    for page in pages:

        file.write(
            f"\n--- PAGE {page['page_number']} ---\n"
        )

        file.write(page["text"])

        file.write("\n")


print("\nExtracted text saved to:")
print(output_path)