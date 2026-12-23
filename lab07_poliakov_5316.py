"""Лабораторная работа № 7. Построение отчётов в PDF и HTML."""

from html import escape
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import xml.etree.ElementTree as ET

FOLDER = Path(__file__).resolve().parent
FILE = FOLDER / "films.xml"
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
        ttk.Button(bar, text="HTML", command=self.on_html).pack(side=tk.RIGHT)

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
        """Загружает данные из films.xml."""
        try:
            self.show_films(read_xml(FILE))
        except (OSError, KeyError, ValueError, ET.ParseError) as error:
            messagebox.showerror("Загрузка", str(error))

    def on_save(self):
        """Сохраняет текущую таблицу в исходный XML-файл."""
        holders = self.get_holders()
        if not holders and not messagebox.askyesno("Сохранение", "Очистить films.xml?"):
            return
        rows = [(*self.records[key][:3], holder) for key, holder in holders.items()]
        try:
            save_xml(FILE, rows)
            self.status.config(text="Сохранён файл films.xml")
        except OSError as error:
            messagebox.showerror("Сохранение", str(error))

    def on_html(self):
        """Создаёт HTML-отчёт из сохранённого XML-файла."""
        try:
            create_html(FILE)
            self.status.config(text="Создан файл films.html")
        except Exception as error:
            messagebox.showerror("HTML", str(error))

    def on_pdf(self):
        """Формирует PDF по сохранённым данным."""
        try:
            create_pdf(FILE)
            self.status.config(text="Создан файл films.pdf")
        except ImportError:
            messagebox.showerror("PDF", "Установите ReportLab: py -m pip install reportlab")
        except Exception as error:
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


if __name__ == "__main__":
    root = tk.Tk()
    app = FilmLibraryApp(root)
    app.create_interface()
    root.mainloop()
