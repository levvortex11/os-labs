from pathlib import Path
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

root = Path(__file__).resolve().parents[1]
out = root / 'report'
out.mkdir(exist_ok=True)


def report(title):
    doc = Document(next((root.parent / 'os-lab4/report').glob('214*.docx')))
    body = doc._element.body
    for element in list(body)[list(body).index(doc.paragraphs[17]._p)+1:]:
        if not element.tag.endswith('sectPr'):
            body.remove(element)
    for i, text in [(6, 'Курсовая работа'), (8, title), (14, 'Дата подготовки отчёта: 17.12.2026')]:
        p = doc.paragraphs[i]
        p.clear()
        run = p.add_run(text)
        run.bold = i != 14
        run.font.size = Pt(18 if i == 6 else 14)
        if i != 14:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.core_properties.title = 'Курсовая работа по ОС. ' + title
    doc.core_properties.author = 'Вихарев Лев Александрович'
    return doc
