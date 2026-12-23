"""Лабораторная работа № 10. Протоколирование работы приложения."""

from html import escape
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import xml.etree.ElementTree as ET
from queue import Queue, Empty
from threading import Thread
import unittest
from unittest.mock import Mock, patch
import logging.config
import sys

FOLDER = Path(__file__).resolve().parent
FILE = FOLDER / "films.xml"
EDITED = FOLDER / "films_edited.xml"
log = logging.getLogger("FilmLibraryApp")
FIELDS = ("id", "director", "title", "holder")


def read_xml(name):
    """Читает код, режиссёра, название и статус каждого фильма."""
    root = ET.parse(name).getroot()
    if root.tag != "films":
        raise ValueError("Ожидался корневой элемент films.")
    rows = [tuple(film.attrib[key] for key in FIELDS) for film in root.findall("film")]
    codes = [row[0] for row in rows]
    if "" in codes or len(set(codes)) != len(codes):
        raise ValueError("У каждого фильма должен быть свой непустой код.")
    return rows


def save_xml(name, rows):
    """Записывает строки таблицы в XML-файл в кодировке UTF-8."""
    root = ET.Element("films")
    for row in rows:
        ET.SubElement(root, "film", dict(zip(FIELDS, row)))
    ET.indent(root)
    ET.ElementTree(root).write(name, encoding="utf-8", xml_declaration=True)


class EmptySearchError(Exception):
    """Пустой поисковый запрос."""


class FilmNotFoundError(Exception):
    """Фильм с указанным названием отсутствует в таблице."""


def configure_logging(debug):
    """INFO и WARN пишутся в films_info.log. В режиме DEBUG видны и детали обмена."""
    level = "DEBUG" if debug else "INFO"
    filename = FOLDER / ("films_debug.log" if debug else "films_info.log")
    logging.addLevelName(logging.WARNING, "WARN")
    logging.config.fileConfig(
        FOLDER / "logging.ini",
        defaults={"log_level": level, "filename": repr(str(filename)).replace("%", "%%")},
        disable_existing_loggers=False,
        encoding="utf-8"
    )


def read_template(name):
    """Читает заголовок и разметку одного из двух шаблонов JRXML."""
    report = ET.parse(FOLDER / name).getroot()
    for element in report.iter():
        element.tag = element.tag.split("}")[-1]
    return report


def field_name(item):
    """Извлекает имя поля из выражения вида $F{title}."""
    return item.findtext("textFieldExpression")[3:-1]


def create_pdf(source):
    """Строит таблицу по заголовкам, ширине и порядку полей pdf.jrxml."""
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

    pdfmetrics.registerFont(TTFont("DejaVu", str(FOLDER / "DejaVuSans.ttf")))
    template = read_template("pdf.jrxml")
    title = template.findtext("title/band/staticText/text")
    headers = template.findall("columnHeader/band/staticText")
    fields = template.findall("detail/band/textField")
    widths = [int(f.find("reportElement").get("width")) for f in fields]
    order = [field_name(f) for f in fields]
    style = ParagraphStyle("cell", fontName="DejaVu", fontSize=10, leading=14)
    data = [[h.findtext("text") for h in headers]]
    for row in read_xml(source):
        film = dict(zip(FIELDS, row))
        data.append([Paragraph(escape(film[key]), style) for key in order])

    blue = headers[0].find("reportElement").get("backcolor")
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "DejaVu"),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(blue)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EDF4F7")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
    ]))
    heading = ParagraphStyle("heading", fontName="DejaVu", fontSize=21,
                             leading=28, spaceAfter=14, textColor=colors.HexColor(blue))
    doc = SimpleDocTemplate(str(FOLDER / "films.pdf"), pagesize=(595, 842),
                            leftMargin=24, rightMargin=24, topMargin=36, title=title)
    doc.build([Paragraph(escape(title), heading), table])


def create_html(source):
    """Формирует HTML-карточки по расположению полей в html.jrxml."""
    template = read_template("html.jrxml")
    title = escape(template.findtext("title/band/staticText/text"))
    width = int(template.get("columnWidth"))
    parts = ['<!doctype html><html lang="ru"><meta charset="utf-8">',
             f'<title>{title}</title>', """
    <style>
      body {font: 16px Arial, sans-serif; color: #183550; background: #edf4f4;
            max-width: 760px; margin: 40px auto; padding: 0 16px}
      article {background: white; margin-bottom: 16px; padding: 20px;
               border-left: 5px solid #08786d; break-inside: avoid}
      div {display: flex; padding: 5px 0; align-items: baseline}
      span {overflow-wrap: anywhere}
    </style>""", f"<body><h1>{title}</h1>"]
    for row in read_xml(source):
        film = dict(zip(FIELDS, row))
        parts.append("<article>")
        previous_y = None
        for item in template.find("detail/band"):
            box = item.find("reportElement")
            font = item.find("textElement/font")
            if box.get("y") != previous_y:
                if previous_y is not None:
                    parts.append("</div>")
                parts.append("<div>")
                previous_y = box.get("y")
            value = (film[field_name(item)] if item.tag == "textField"
                     else item.findtext("text"))
            percent = 100 * int(box.get("width")) / width
            weight = "bold" if font.get("isBold") == "true" else "normal"
            style = (f'width:{percent:.3f}%; color:{box.get("forecolor")}; '
                     f'font-size:{font.get("size")}pt; font-weight:{weight}')
            parts.append(f'<span style="{style}">{escape(value)}</span>')
        parts.append("</div></article>")
    parts.append("</body></html>")
    (FOLDER / "films.html").write_text("\n".join(parts), encoding="utf-8")


class ReportJob:
    """Работа трёх потоков с журналом событий.

    INFO отмечает завершённые действия, WARN сообщает об ошибках и отмене,
    DEBUG показывает ожидание данных, имена файлов и коды изменённых записей.
    """

    def __init__(self):
        self.messages = Queue()  # Результаты для главного окна
        self.changes = Queue()   # Данные формы после нажатия «Сохранить»
        self.files = Queue()     # Путь к полностью записанному XML

    def start(self):
        """Запускает три потока одновременно."""
        for name, action in [("Загрузка", self.load), ("Изменение", self.edit),
                             ("Отчёт", self.report)]:
            Thread(target=action, name=name, daemon=True).start()

    def load(self):
        """Первый поток передаёт исходные строки главному окну."""
        try:
            log.debug("Чтение %s", FILE.name)
            rows = read_xml(FILE)
            log.info("Загружено фильмов: %d", len(rows))
            self.messages.put(("loaded", rows))
        except Exception as error:
            self.changes.put(None)
            log.warning("Ошибка обработки данных: %s", error, exc_info=True)
            self.messages.put(("error", str(error)))

    def edit(self):
        """Второй поток ждёт данных формы, изменяет статусы и записывает XML."""
        log.debug("Ожидание изменений в экранной форме")
        task = self.changes.get()
        if task is None:
            self.files.put(None)
            return
        try:
            records, holders = task
            rows = []
            for code, holder in holders.items():
                old = records[code]
                if old[3] != holder:
                    log.debug("Изменён статус фильма %s", code)
                rows.append((code, old[1], old[2], holder))
            save_xml(EDITED, rows)
            log.info("Записано строк: %d, файл %s", len(rows), EDITED.name)
            self.files.put(EDITED)
        except Exception as error:
            self.files.put(None)
            log.warning("Ошибка обработки данных: %s", error, exc_info=True)
            self.messages.put(("error", str(error)))

    def report(self):
        """Третий поток приступает к отчёту только после закрытия XML-файла."""
        log.debug("Ожидание завершения записи XML")
        source = self.files.get()
        if source is None:
            return
        try:
            create_html(source)
            log.info("Создан отчёт films.html")
            self.messages.put(("done", "Сохранены films_edited.xml и films.html"))
        except Exception as error:
            log.warning("Ошибка обработки данных: %s", error, exc_info=True)
            self.messages.put(("error", str(error)))


class FilmLibraryApp:
    """Экранная форма «Фильмотека»."""

    def __init__(self, root):
        self.root = root
        self.root.title("Фильмотека")
        self.root.geometry("870x470")
        self.records = {}
        self.editing = False

    def create_interface(self):
        """Создаёт панель кнопок, таблицу и поля поиска."""
        bar = ttk.Frame(self.root, padding=6)
        bar.pack(fill=tk.X)
        self.load_button = ttk.Button(bar, text="Загрузить", command=self.on_load)
        self.load_button.pack(side=tk.LEFT)
        self.edit_buttons = []
        for label, action in [("Сохранить", self.on_save), ("Добавить", self.on_add),
                              ("Удалить", self.on_delete), ("Редактировать", self.on_edit)]:
            button = ttk.Button(bar, text=label, command=action, state=tk.DISABLED)
            button.pack(side=tk.LEFT, padx=3)
            self.edit_buttons.append(button)
        self.pdf_button = ttk.Button(bar, text="PDF", command=self.on_pdf)
        self.pdf_button.pack(side=tk.RIGHT, padx=3)
        self.pdf_button.config(state=tk.DISABLED)

        self.status = ttk.Label(self.root, text="Выберите «Загрузить»", padding=6)
        self.status.pack(side=tk.BOTTOM, fill=tk.X)
        search = ttk.Frame(self.root, padding=6)
        search.pack(side=tk.BOTTOM, fill=tk.X)
        ttk.Label(search, text="Режиссёр:").pack(side=tk.LEFT)
        self.director_combo = ttk.Combobox(search, state="readonly", width=23,
                                           values=["Все режиссёры"])
        self.director_combo.current(0)
        self.director_combo.pack(side=tk.LEFT, padx=5)
        self.director_combo.bind("<<ComboboxSelected>>", self.on_director_select)
        ttk.Label(search, text="Название фильма:").pack(side=tk.LEFT)
        self.search_entry = ttk.Entry(search, width=24)
        self.search_entry.pack(side=tk.LEFT, padx=5)
        ttk.Button(search, text="Поиск", command=self.on_search).pack(side=tk.LEFT)

        frame = ttk.Frame(self.root, padding=6)
        frame.pack(fill=tk.BOTH, expand=True)
        self.films_tree = ttk.Treeview(frame, columns=FIELDS, show="headings")
        for key, title, size in zip(FIELDS, ("Код", "Режиссёр", "Фильм", "Статус / Владелец"),
                                    (65, 200, 260, 180)):
            self.films_tree.heading(key, text=title)
            self.films_tree.column(key, width=size)
        scroll = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.films_tree.yview)
        self.films_tree.configure(yscrollcommand=scroll.set)
        self.films_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.films_tree.bind("<Double-1>", self.on_table_click)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def on_close(self):
        """Разрешает закрытие после окончания записи файлов."""
        if self.editing:
            log.warning("Окно закрыто до сохранения данных")
            self.job.changes.put(None)
        elif self.load_button.instate(["disabled"]):
            self.status.config(text="Дождитесь завершения операции.")
            return
        self.root.destroy()

    def set_editing(self, enabled):
        """Разрешает изменение данных только после заполнения таблицы."""
        self.editing = enabled
        for button in self.edit_buttons:
            button.config(state=tk.NORMAL if enabled else tk.DISABLED)

    def show_films(self, rows):
        """Заполняет таблицу. Строковый идентификатор сохраняет нули в кодах."""
        tree = self.films_tree
        tree.delete(*tree.get_children())
        self.records = {row[0]: row for row in rows}
        for row in rows:
            tree.insert("", tk.END, iid=row[0], values=row)
        self.director_combo.config(values=["Все режиссёры"] + sorted({r[1] for r in rows}))
        self.director_combo.current(0)
        self.set_editing(True)
        self.status.config(text="Загружен файл films.xml")

    def get_holders(self):
        """Возвращает статусы оставшихся в таблице фильмов по их кодам."""
        tree = self.films_tree
        return {key: tree.set(key, "holder") for key in tree.get_children()}

    def on_load(self):
        """Начинает новый цикл загрузки, редактирования и построения отчёта."""
        self.load_button.config(state=tk.DISABLED)
        self.pdf_button.config(state=tk.DISABLED)
        self.status.config(text="Загрузка films.xml…")
        self.job = ReportJob()
        self.job.start()
        self.check_result()

    def on_save(self):
        """После заполнения формы отправляет изменения второму потоку."""
        if not self.editing:
            return
        holders = self.get_holders()
        if not holders and not messagebox.askyesno("Сохранение", "Записать пустой список?"):
            return
        self.set_editing(False)
        self.status.config(text="Сохранение XML и построение HTML…")
        log.info("Нажата кнопка сохранения")
        self.job.changes.put((self.records.copy(), holders))
        self.check_result()

    def check_result(self):
        """Получает ответ потока, не блокируя цикл обработки событий Tk."""
        try:
            kind, data = self.job.messages.get_nowait()
        except Empty:
            self.root.after(50, self.check_result)
            return
        if kind == "loaded":
            log.debug("Передача строк в таблицу")
            self.show_films(data)
            return
        self.load_button.config(state=tk.NORMAL)
        if kind == "error":
            self.status.config(text="Ошибка. Загрузите данные заново.")
            messagebox.showerror("Фильмотека", data)
        else:
            self.pdf_button.config(state=tk.NORMAL)
            self.status.config(text=data)

    def on_pdf(self):
        """Формирует PDF по сохранённым данным."""
        try:
            log.debug("Подготовка PDF из %s", EDITED.name)
            create_pdf(EDITED)
            log.info("Создан отчёт films.pdf")
            self.status.config(text="Создан файл films.pdf")
        except ImportError:
            log.warning("Библиотека ReportLab недоступна")
            messagebox.showerror("PDF", "Установите ReportLab: py -m pip install reportlab")
        except Exception as error:
            log.warning("Ошибка PDF: %s", error)
            messagebox.showerror("PDF", str(error))

    def on_add(self):
        """Добавляет заготовку записи с очередным свободным кодом."""
        number = max((int(key) for key in self.records if key.isdecimal()), default=0) + 1
        code = f"{number:03d}"
        row = (code, "Новый Режиссёр", "Новый Фильм", "В фильмотеке")
        self.records[code] = row
        self.films_tree.insert("", tk.END, iid=code, values=row)
        self.status.config(text="Изменения не сохранены")

    def get_selected_item(self):
        """Возвращает код выбранного фильма. При отсутствии выбора возникает IndexError."""
        return self.films_tree.selection()[0]

    def on_delete(self):
        """Удаляет выбранные строки из таблицы."""
        try:
            self.get_selected_item()
        except IndexError:
            messagebox.showerror("Удаление", "Выберите строку для удаления!")
            return
        self.films_tree.delete(*self.films_tree.selection())
        self.status.config(text="Изменения не сохранены")

    def on_edit(self):
        """Изменяет только поле «Статус / Владелец» выбранного фильма."""
        try:
            key = self.get_selected_item()
        except IndexError:
            messagebox.showerror("Редактирование", "Выберите фильм!")
            return
        holder = simpledialog.askstring("Редактирование", "Статус / Владелец",
                                        initialvalue=self.films_tree.set(key, "holder"),
                                        parent=self.root)
        if holder and holder.strip():
            self.films_tree.set(key, "holder", holder.strip())
            self.status.config(text="Изменения не сохранены")

    def check_search_text(self, text):
        """Проверяет запрос и при пустом вводе вызывает EmptySearchError."""
        text = text.strip()
        if not text or text == "Название фильма":
            raise EmptySearchError("Вы не ввели название фильма для поиска")
        return text

    def find_film(self, title):
        """Ищет часть названия без учёта регистра. При неудаче вызывает FilmNotFoundError."""
        for key in self.films_tree.get_children():
            if title.casefold() in self.films_tree.set(key, "title").casefold():
                return key
        raise FilmNotFoundError(f"Фильм по запросу «{title}» не найден.")

    def on_search(self):
        """Выделяет первую подходящую строку или сообщает о неудачном поиске."""
        try:
            title = self.check_search_text(self.search_entry.get())
            key = self.find_film(title)
            self.films_tree.selection_set(key)
            self.films_tree.see(key)
        except (EmptySearchError, FilmNotFoundError) as error:
            log.warning("%s: %s", type(error).__name__, error)
            messagebox.showwarning(type(error).__name__, str(error))

    def on_director_select(self, event):
        """Показывает имя режиссёра, выбранного в списке."""
        messagebox.showinfo("Выбор списка", f"Выбран режиссёр: {self.director_combo.get()}")

    def on_table_click(self, event):
        """Вызывает редактор только по двойному щелчку в последнем столбце."""
        key = self.films_tree.identify_row(event.y)
        if self.editing and key and self.films_tree.identify_column(event.x) == "#4":
            self.films_tree.selection_set(key)
            self.on_edit()
            return "break"


class FilmLibraryAppTest(unittest.TestCase):
    """Модульные тесты обработчиков формы. Открывать окно не требуется."""

    def setUp(self):
        """Заменяет виджеты тестовыми объектами с двумя фильмами."""
        self.app = FilmLibraryApp(Mock())
        self.app.editing = True
        self.app.search_entry = Mock()
        self.app.director_combo = Mock()
        self.app.status = Mock()
        self.tree = self.app.films_tree = Mock()
        titles = {"001": "Криминальное чтиво", "002": "Интерстеллар"}
        self.tree.get_children.return_value = tuple(titles)
        self.tree.set.side_effect = lambda key, column: titles[key]

    def test_on_search(self):
        """Поиск по части названия выделяет правильный фильм."""
        self.app.search_entry.get.return_value = "  СТЕЛЛ  "
        self.app.on_search()
        self.tree.selection_set.assert_called_once_with("002")

    def test_empty_search(self):
        """Пустой запрос вызывает предупреждение."""
        self.app.search_entry.get.return_value = "  "
        with patch.object(messagebox, "showwarning") as warn:
            self.app.on_search()
        self.assertEqual(warn.call_args.args[0], "EmptySearchError")
        self.tree.selection_set.assert_not_called()

    def test_film_not_found(self):
        """При отсутствии совпадений возникает FilmNotFoundError."""
        with self.assertRaises(FilmNotFoundError):
            self.app.find_film("Солярис")

    def test_on_director_select(self):
        """Сообщение содержит имя выбранного режиссёра."""
        self.app.director_combo.get.return_value = "Кристофер Нолан"
        with patch.object(messagebox, "showinfo") as info:
            self.app.on_director_select(None)
        info.assert_called_once_with("Выбор списка", "Выбран режиссёр: Кристофер Нолан")

    def test_on_table_click(self):
        """Редактор открывается только в столбце статуса."""
        event = Mock(x=10, y=30)
        self.tree.identify_row.return_value = "002"
        with patch.object(self.app, "on_edit") as edit:
            self.tree.identify_column.return_value = "#3"
            self.app.on_table_click(event)
            edit.assert_not_called()
            self.tree.identify_column.return_value = "#4"
            self.app.on_table_click(event)
            edit.assert_called_once_with()
            self.tree.selection_set.assert_called_once_with("002")

    def test_on_edit(self):
        """После подтверждения изменяется только владелец."""
        self.tree.selection.return_value = ("002",)
        self.tree.set.side_effect = None
        self.tree.set.return_value = "В фильмотеке"
        with patch.object(simpledialog, "askstring", return_value="Сидоров А.В."):
            self.app.on_edit()
        self.tree.set.assert_called_with("002", "holder", "Сидоров А.В.")


if __name__ == "__main__":
    configure_logging("--debug" in sys.argv)
    log.info("Запуск приложения")
    root = tk.Tk()
    app = FilmLibraryApp(root)
    app.create_interface()
    root.mainloop()
    log.info("Завершение приложения")
