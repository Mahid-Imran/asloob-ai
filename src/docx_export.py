"""Small, text-only DOCX export with Urdu RTL properties and no active content."""
from io import BytesIO
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
ET.register_namespace('w', W)


def w(name):
    return '{' + W + '}' + name


def export_docx(pages):
    document = ET.Element(w('document'))
    body = ET.SubElement(document, w('body'))
    for page_index, page in enumerate(pages):
        if page_index:
            paragraph = ET.SubElement(body, w('p'))
            run = ET.SubElement(paragraph, w('r'))
            ET.SubElement(run, w('br'), {w('type'): 'page'})
        for line in page['text'].split('\n'):
            paragraph = ET.SubElement(body, w('p'))
            properties = ET.SubElement(paragraph, w('pPr'))
            rtl = bool(re.search(r'[\u0600-\u06ff]', line))
            if rtl:
                ET.SubElement(properties, w('bidi'))
            ET.SubElement(properties, w('spacing'), {w('after'): '80', w('line'): '400', w('lineRule'): 'auto'})
            ET.SubElement(properties, w('jc'), {w('val'): 'start'})
            run = ET.SubElement(paragraph, w('r'))
            run_properties = ET.SubElement(run, w('rPr'))
            ET.SubElement(run_properties, w('rFonts'), {w('ascii'): 'Arial', w('hAnsi'): 'Arial', w('cs'): 'Arial'})
            ET.SubElement(run_properties, w('sz'), {w('val'): '24'})
            ET.SubElement(run_properties, w('szCs'), {w('val'): '28'})
            if rtl:
                ET.SubElement(run_properties, w('rtl'))
                ET.SubElement(run_properties, w('lang'), {w('bidi'): 'ur-PK'})
            text = ET.SubElement(run, w('t'), {'{http://www.w3.org/XML/1998/namespace}space': 'preserve'})
            text.text = line
    section = ET.SubElement(body, w('sectPr'))
    ET.SubElement(section, w('pgSz'), {w('w'): '12240', w('h'): '15840'})
    ET.SubElement(section, w('pgMar'), {w('top'): '1440', w('right'): '1440', w('bottom'): '1440', w('left'): '1440'})
    types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
             '</Types>')
    relationships = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                     '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                     '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
                     '</Relationships>')
    buffer = BytesIO()
    with ZipFile(buffer, 'w', ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml', types)
        archive.writestr('_rels/.rels', relationships)
        archive.writestr('word/document.xml', ET.tostring(document, encoding='utf-8', xml_declaration=True))
    return buffer.getvalue()
