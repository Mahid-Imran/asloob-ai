import pymupdf

PDF_PATH = r"D:\Asloob\test_pdfs\known_match.pdf"

doc = pymupdf.open(PDF_PATH)

print("Total pages:", len(doc))

for i, page in enumerate(doc):

    text = page.get_text("text", sort=False)

    print("\nPAGE:", i + 1)

    print("\nNORMAL PRINT:")
    print(text)

    print("\nREPR:")
    print(repr(text))

    print("\nTEXT LENGTH:")
    print(len(text))

doc.close()