"""Reproducible lab 3 report: supplied template, real tests, complete sources."""
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape
import json
from docx import Document
from docx.shared import Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Preformatted, Table, TableStyle, Spacer, PageBreak

root = Path(__file__).resolve().parents[1]
out = root / 'report'
results = json.loads((root / 'tests/results.json').read_text())
sanitizers = json.loads((root / 'tests/sanitizers.json').read_text())
demo = json.loads((out / 'ipc_demo.json').read_text())
assert len(results['tests']) == 31 and all(t['passed'] for t in results['tests'])
assert len(sanitizers['tests']) == 31 and all(t['passed'] for t in sanitizers['tests'])
assert demo['filesystem'] == 'tmpfs' and demo['removed_after_exit']
blocks = []
def heading(s): blocks.append(('h', s))
def para(s): blocks.append(('p', s))
def code(s): blocks.append(('code', s.expandtabs(4)))
def table(rows): blocks.append(('table', rows))

heading('Постановка задачи')
para('Лабораторная работа №3 по курсу «Операционные системы». Вариант 3. Студент: Вихарев Лев Александрович, группа М8О-214БВ-25. Вариант сохраняется из лабораторной №1: последовательное деление первого целого числа строки на остальные.')
para('Цель — приобрести навыки взаимодействия процессов посредством отображения памяти и синхронизации семафорами. Основная программа создаёт дочерний процесс, представленный отдельной программой. Первой строкой пользователь задаёт имя выходного файла, последующими — команды из произвольного количества int. Ребёнок проверяет нулевой делитель, вычисляет результат каждой строки и записывает его в файл. При делении на ноль оба процесса завершаются.')
para('По дополнительным указаниям преподавателя обмен должен использовать именованный shared memory объект, размещённый в оперативной памяти, а не обычный файл проекта. Имена памяти и семафоров должны различаться для каждой запущенной пары. Реализация выполнена для Linux/POSIX, проверена в Ubuntu через WSL2. Условия PDF и дополнительные указания рассматриваются совместно.')
heading('Shared memory и memory mapping')
para('Shared memory — именованный объект, общий для процессов. shm_open создаёт или открывает объект и возвращает дескриптор; новый объект имеет нулевой размер, поэтому ftruncate задаёт размер общей структуры. mmap с MAP_SHARED отображает этот объект в виртуальное адресное пространство процесса. Оба процесса открывают одно имя, но могут получить разные виртуальные адреса. Shared memory и memory mapping не тождественны: первая является объектом хранения, второе — механизмом отображения. mmap также может отображать обычные файлы, но здесь передаётся именно дескриптор shm_open.')
para('В Linux именованные POSIX shared memory объекты представлены в /dev/shm, в проверенной системе это tmpfs. Это не обычный дисковый файл с входными данными. Файл результатов ребёнок создаёт отдельно через open, как требуется вариантом. Закрытие дескриптора после mmap не уничтожает отображение. munmap удаляет отображение; shm_unlink удаляет имя, окончательное освобождение зависит от оставшихся ссылок.')
heading('Метод и протокол обмена')
para('Вместо pipe1/pipe2 из первой работы используется один общий блок и два именованных семафора. Структура shared_block содержит parent_pid, length, eof, failed и data[4096]. length — число байтов в текущем блоке, eof — конец ввода, failed — ошибка обработки. Буфер ограничивает размер одной передачи, но не длину строки: парсер ребёнка сохраняет состояние между блоками, включая знак и часть числа.')
code('parent -> shared_block -> child -> result.txt\n'
     'parent: write frame -> post(ready) -> wait(done)\n'
     'child:  wait(ready) -> parse/write -> post(done)')
table([
    ['Этап', 'Родитель', 'Ребёнок'],
    ['Подготовка', 'shm_open, ftruncate, mmap; sem_open с начальными 0; fork и execv', 'Открывает переданные в argv имена и файл результата'],
    ['Подтверждение старта', 'Ждёт done, проверяет failed', 'После успешного подключения и открытия файла публикует done'],
    ['Передача', 'Читает stdin в data, задаёт length/eof, публикует ready', 'Ожидает ready; во время ожидания данные не трогает'],
    ['Обработка', 'Ждёт done и не перезаписывает блок', 'Разбирает числа, пишет строки результатов, задаёт failed и публикует done'],
    ['Завершение', 'При EOF/ошибке ждёт ребёнка, закрывает и удаляет IPC', 'На EOF завершает последнюю строку, закрывает файл и отображение'],
])
para('Два семафора явно задают очередность производителя и потребителя. Начальное значение обоих — 0; первое post(done) является подтверждением старта. Затем каждому блоку соответствует одно post(ready) и одно post(done). Семафор здесь не просто заменяет мьютекс: ready означает готовность новых данных, done — возможность их следующей перезаписи. После успешного ожидания видны опубликованные другой стороной записи; volatile для полей структуры не требуется.')
para('Использован sem_timedwait — блокирующий вариант sem_wait с абсолютным тайм-аутом 100 мс. После истечения интервала проверяется состояние другого процесса, затем ожидание продолжается; общего лимита обработки нет. Это позволяет не зависать при ошибке exec или смерти процесса. poll с таким же интервалом наблюдает только stdin, waitpid проверяет ребёнка. Команды и подтверждения не передаются через сигналы или каналы. SIGINT/SIGTERM используются для корректного завершения, а не передачи данных.')
heading('Имена, права и очистка')
para('Имя имеет вид /oslab3_<PID>_<секунды>_<наносекунды>_<попытка>_<тип>. Тип m обозначает память, r — ready, d — done. PID и CLOCK_MONOTONIC различают экземпляры; O_CREAT|O_EXCL не позволяет перезаписать существующий объект. При конфликте выполняется новая попытка. Права создаваемых объектов — 0600. Ветви частичного создания удаляют только объекты, которыми владеет текущая пара.')
para('Ребёнок получает имя выходного файла и три имени IPC через argv, открывает их без O_CREAT и проверяет размер памяти. После нормального обмена родитель дожидается ребёнка, выполняет munmap, sem_close, shm_unlink и sem_unlink. При SIGINT/SIGTERM родитель останавливает ребёнка и очищает объекты. Ребёнок периодически проверяет getppid и при смерти уже подключённого родителя удаляет имена. Одновременный SIGKILL обоих процессов либо гибель родителя до подключения ребёнка не дают универсальной гарантии очистки: выполняющего очистку процесса может не остаться.')
heading('Разбор программы и системные ошибки')
table([
    ['Файл / функция', 'Назначение'],
    ['parent.c: main, read_filename', 'Читает имя файла, создаёт IPC и отдельного ребёнка, передаёт блоки и выполняет завершающую очистку'],
    ['parent.c: child_finished, wait_ack', 'Проверяет завершение ребёнка без блокировки и ожидает подтверждение без зависания при его смерти'],
    ['child.c: main, wait_data', 'Подключается по именам, открывает результат, принимает блоки и проверяет жив ли родитель'],
    ['ipc.h', 'Описание shared_block, генерация имён, создание/подключение объектов, ожидание и освобождение'],
    ['parser.h', 'Сохранённый из лабораторной №1 потоковый разбор int, деление и запись завершённой строки'],
    ['common.h', 'write с обработкой коротких записей/EINTR, диагностика errno и закрытие дескрипторов'],
])
para('Проверяются результаты системных вызовов и операций семафоров. EINTR повторяет прерванную операцию либо возвращает управление для проверки флага завершения. EEXIST при создании имён не приводит к удалению чужого объекта. При ошибке открытия файла ребёнок устанавливает failed и публикует стартовый done. При арифметической ошибке failed передаётся перед подтверждением блока; родитель завершается, даже если пользователь не закрыл stdin. Непредвиденное завершение ребёнка обнаруживается через waitpid.')
para('Деление выполняется целочисленно слева направо, с усечением к нулю. Проверяются диапазон int, нулевой делитель и INT_MIN/−1. Строка из одного числа допустима. Пустая команда, одиночный знак и неверный символ являются ошибкой. Результаты ранее успешных строк сохраняются; ошибочная и последующие строки не записываются. EOF без последнего перевода строки завершает текущую непустую команду. Пустой поток команд допустим, имя файла ограничено 4095 байтами.')
para('В основной программе нет stdio, malloc, функций преобразования чисел или строк стандартной библиотеки. Применены POSIX-интерфейсы и собственные вспомогательные функции. POSIX-функции доступны через системную libc, поэтому это не сборка без libc. Python и стандартная библиотека вне основной программы используются в проверках и генераторе отчёта.')
heading('Сборка и пример запуска')
code('make\n./parent\n\nresult.txt\n100 2 5\n-20 3\n7\n0 5\n\n# Ctrl+D на пустой строке, затем:\ncat result.txt')
para('Результат в файле: 10, −6, 7, 0 — по одному числу в строке. ./parent < examples/input.txt выполняет готовый пример. Ребёнка вручную запускать не нужно. Из другой папки используется /path/parent /path/child. Выходной файл создаётся относительно текущего каталога запуска; существующий файл перезаписывается. В терминал результаты не дублируются, ошибки выводятся в stderr.')
heading('Фактическая демонстрация именованных объектов')
para(f"Скрипт tools/inspect_ipc.py зафиксировал родителя PID {demo['parent_pid']} и ребёнка PID {demo['child_pid']}, тип файловой системы /dev/shm: {demo['filesystem']}. Три имени одновременно присутствовали во время работы, затем были удалены. Для отображения shared memory в /proc/PID/maps указан rw-s; у обоих процессов один inode объекта и разные виртуальные адреса.")
for name in demo['objects']: code(name)
for pid, lines in demo['mappings'].items():
    para('PID ' + pid + ':')
    # Keep long mapping lines readable in the PDF.
    line = lines[0].split()
    code(' '.join(line[:5]) + '\n' + line[-1])
para('Для ручной проверки: оставить parent работающим после ввода имени файла, в другом терминале выполнить ls -l /dev/shm и ps -C parent,child -o pid,ppid,stat,comm. После Ctrl+D объекты пары исчезают. Файлы sem.* являются представлением POSIX-семафоров Linux.')
heading('Проверка корректности')
para(f"Обычная сборка: {results['environment']}; {results['compiler']}. Флаги -std=c11 -O2 -fno-builtin -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror, линковка -pthread -lrt. Выполнен make test: 31 сценарий, все прошли. Повторены все 31 сценарий с -fsanitize=address,undefined; все прошли без диагностик санитайзеров. Результаты сохранены в tests/results.json и tests/sanitizers.json.")
table([['№', 'Сценарий', 'Результат']] + [[str(i), t['name'], 'PASS'] for i, t in enumerate(results['tests'], 1)])
para('Проверка одновременно работающих пар создаёт 12 пар, удерживает их активными, проверяет 36 разных имён, права 0600, общие отображения и независимые результаты, затем отсутствие утечек имён. Отдельные сценарии проверяют открытый stdin при делении на ноль, ошибку exec, /dev/full, убийство ребёнка, SIGTERM и SIGKILL родителя после подключения. Исполняемые файлы проверены через nm: есть shm_open/mmap/sem_open/sem_timedwait/sem_post и нет pipe/pipe2/mkfifo.')
heading('Вывод')
para('Программа первой лабораторной переделана с сохранением варианта и арифметики. Вместо каналов данные и подтверждения передаются через именованную разделяемую память и два семафора. Разделены создание объекта и его отображение, реализованы уникальные имена для независимых пар, обработка EOF и ошибок, освобождение ресурсов. Потоковая обработка позволяет передавать строки длиннее общей области без увеличения её размера. Фактические проверки подтвердили корректность расчётов, независимость экземпляров и очистку в проверенных сценариях; исчерпывающей гарантии для всех отказов ОС тесты не дают.')
para('Материалы: предоставленные PDF лабораторных №1 и №3; дополнительные указания преподавателя; пример https://gist.github.com/vladeemerr/3463db24df4f2386e98ec687f57a9949. В реализации не скопированы постоянные имена из примера; применены динамические имена и явный двухсемафорный протокол.')
blocks.append(('page', None))
heading('Приложение. Исходные тексты')
for name in ('parent.c', 'child.c', 'ipc.h', 'parser.h', 'common.h', 'Makefile'):
    heading(name)
    code((root / name).read_text(encoding='utf-8'))

date_text = date(2026, 11, 19).strftime('%d.%m.%Y')
doc = Document(root.parent / 'os-lab1/materials/report-template.docx')
for item in list(doc._element.body):
    if not item.tag.endswith('sectPr'): doc._element.body.remove(item)
normal = next(s for s in doc.styles if s.style_id == 'Normal')
normal.font.name = 'Times New Roman'; normal.font.size = Pt(12)
for index, text in enumerate(('Московский авиационный институт', '(Национальный исследовательский университет)',
             'Институт №8 «Компьютерные науки и прикладная математика»',
             'Кафедра №806 «Вычислительная математика и программирование»', '', '',
             'Лабораторная работа №3', 'по курсу «Операционные системы»', 'Вариант 3', '', '',
             'Вихарев Лев Александрович', 'М8О-214БВ-25', 'Преподаватель: Бахарев В.Д.',
             'Дата подготовки отчёта: ' + date_text, '', 'Москва, 2026')):
    paragraph = doc.add_paragraph(text)
    paragraph.alignment = 1 if index < 11 or index == 17 else 2
    if index in (6, 7, 8):
        for run in paragraph.runs: run.bold = True
doc.add_page_break()
for kind, value in blocks:
    if kind == 'h': doc.add_heading(value, level=1)
    elif kind == 'p': doc.add_paragraph(value)
    elif kind == 'page': doc.add_page_break()
    elif kind == 'code':
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(6)
        p.paragraph_format.line_spacing = 1
        run = p.add_run(value); run.font.name = 'Courier New'; run.font.size = Pt(8)
    else:
        t = doc.add_table(rows=0, cols=len(value[0]))
        borders = OxmlElement('w:tblBorders')
        for side in ('top','left','bottom','right','insideH','insideV'):
            border = OxmlElement('w:' + side)
            border.set(qn('w:val'), 'single'); border.set(qn('w:sz'), '4')
            borders.append(border)
        t._tbl.tblPr.append(borders)
        for row in value:
            for cell, text in zip(t.add_row().cells, row): cell.text = text
doc.core_properties.title = 'Лабораторная работа №3. Вариант 3'
doc.core_properties.author = 'Вихарев Лев Александрович'
doc.save(out / '214_Вихарев_Лаб3.docx')

fonts = Path('C:/Windows/Fonts')
pdfmetrics.registerFont(TTFont('Body', str(fonts / 'times.ttf')))
pdfmetrics.registerFont(TTFont('Bold', str(fonts / 'timesbd.ttf')))
pdfmetrics.registerFont(TTFont('Mono', str(fonts / 'cour.ttf')))
body = ParagraphStyle('body', fontName='Body', fontSize=12, leading=16, spaceAfter=8)
head = ParagraphStyle('head', parent=body, fontName='Bold', fontSize=14, leading=18, spaceBefore=10, keepWithNext=True)
mono = ParagraphStyle('mono', fontName='Mono', fontSize=7.5, leading=9, spaceAfter=8)
cell_style = ParagraphStyle('cell', parent=body, fontSize=10, leading=12)
center = ParagraphStyle('center', parent=body, alignment=TA_CENTER)
title = ParagraphStyle('title', parent=center, fontName='Bold', fontSize=17, leading=23)
right = ParagraphStyle('right', parent=body, alignment=TA_RIGHT)
story = []
for text in ('Московский авиационный институт', '(Национальный исследовательский университет)',
             'Институт №8 «Компьютерные науки и прикладная математика»',
             'Кафедра №806 «Вычислительная математика и программирование»'):
    story.append(Paragraph(escape(text), center))
story += [Spacer(1, 75), Paragraph('Лабораторная работа №3<br/>«Операционные системы»<br/>Вариант 3', title), Spacer(1, 115)]
for text in ('Вихарев Лев Александрович', 'М8О-214БВ-25', 'Преподаватель: Бахарев В.Д.', 'Дата подготовки отчёта: ' + date_text):
    story.append(Paragraph(escape(text), right))
story += [Spacer(1, 100), Paragraph('Москва, 2026', center), PageBreak()]
for kind, value in blocks:
    if kind == 'h': story.append(Paragraph(escape(value), head))
    elif kind == 'p': story.append(Paragraph(escape(value), body))
    elif kind == 'page': story.append(PageBreak())
    elif kind == 'code': story.append(Preformatted(value, mono))
    else:
        data = [[Paragraph(escape(text), cell_style) for text in row] for row in value]
        widths = [155,340] if len(value[0]) == 2 else ([30,410,55] if value[0][0] == '№' else [90,202,203])
        t = Table(data, colWidths=widths, repeatRows=1, hAlign='LEFT')
        t.setStyle(TableStyle([('GRID',(0,0),(-1,-1),.4,colors.grey),('BACKGROUND',(0,0),(-1,0),colors.HexColor('#eeeeee')),('VALIGN',(0,0),(-1,-1),'TOP')]))
        story.extend([t, Spacer(1, 8)])
def page_number(canvas, document):
    if document.page > 1:
        canvas.setFont('Body', 10)
        canvas.drawCentredString(A4[0]/2, 22, str(document.page))
SimpleDocTemplate(str(out / '214_Вихарев_Лаб3.pdf'), pagesize=A4,
                  leftMargin=50, rightMargin=50, topMargin=32, bottomMargin=38,
                  title='Лабораторная работа №3. Вариант 3', author='Вихарев Лев Александрович').build(story, onFirstPage=page_number, onLaterPages=page_number)
print('Report DOCX and PDF created')
