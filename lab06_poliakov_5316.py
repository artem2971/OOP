"""Лабораторная работа № 6. Обработка XML-документов."""
import xml.etree.ElementTree as ET
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

FILE = Path(__file__).with_name("films.xml")


def read_xml(name):
    """Читает код, режиссёра, название и статус каждого фильма."""
    root = ET.parse(name).getroot()
    if root.tag != "films":
        raise ValueError("Ожидался корневой элемент films.")
    rows = []
    for film in root.findall("film"):
        rows.append((film.attrib["id"], film.attrib["director"],
                     film.attrib["title"], film.attrib["holder"]))
    return rows


def save_xml(name, rows):
    """Записывает строки таблицы в XML-файл в кодировке UTF-8."""
    root = ET.Element("films")
    for code, director, title, holder in rows:
        ET.SubElement(root, "film", id=code, director=director,
                      title=title, holder=holder)
    ET.indent(root)
    ET.ElementTree(root).write(name, encoding="utf-8",
                               xml_declaration=True)


class EmptySearchError(Exception):
    """
    Собственное исключение «Пустой поисковый запрос».
    Генерируется, когда поле поиска пустое или содержит подсказку.
    """

    def __init__(self):
        """Создаёт исключение с текстом сообщения об ошибке."""
        super().__init__("Вы не ввели название фильма для поиска")


class FilmNotFoundError(Exception):
    """
    Собственное исключение «Фильм не найден».
    Генерируется, когда в таблице нет фильма по введённому запросу.
    """

    def __init__(self, title):
        """Создаёт исключение с названием ненайденного фильма."""
        super().__init__(f"Фильм по запросу '{title}' не найден.")


class FilmLibraryApp:
    """
    Класс «Приложение».
    Реализует графический интерфейс для учёта фильмов в фильмотеке.
    """

    def __init__(self, root):
        """Инициализация главного окна приложения."""
        self.root = root
        self.root.title("Фильмотека")
        self.root.geometry("800x500")

    def create_interface(self):
        """
        Метод построения и визуализации экранной формы.
        Создаёт панель инструментов, таблицу фильмов и панель поиска.
        """
        toolbar = ttk.Frame(self.root, padding=6)
        toolbar.pack(side=tk.TOP, fill=tk.X)

        ttk.Button(toolbar, text="Загрузить", command=self.on_load).pack(side=tk.LEFT)
        self.btn_save = ttk.Button(toolbar, text="Сохранить", command=self.on_save)
        self.btn_save.config(state=tk.DISABLED)
        self.btn_save.pack(side=tk.LEFT, padx=3)

        btn_add = ttk.Button(toolbar, text="Добавить", command=self.on_add)
        btn_add.pack(side=tk.LEFT, padx=3)

        btn_delete = ttk.Button(toolbar, text="Удалить", command=self.on_delete)
        btn_delete.pack(side=tk.LEFT, padx=3)

        btn_edit = ttk.Button(toolbar, text="Редактировать", command=self.on_edit)
        btn_edit.pack(side=tk.LEFT, padx=3)

        table_frame = ttk.Frame(self.root)
        table_frame.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        columns = ("film_id", "director", "title", "holder")
        self.films_tree = ttk.Treeview(table_frame, columns=columns, show="headings")

        self.films_tree.heading("film_id", text="Код")
        self.films_tree.heading("director", text="Режиссёр")
        self.films_tree.heading("title", text="Фильм")
        self.films_tree.heading("holder", text="Статус / Владелец")

        self.films_tree.column("film_id", width=75, anchor=tk.CENTER)
        self.films_tree.column("director", width=210)
        self.films_tree.column("title", width=270)
        self.films_tree.column("holder", width=160)

        scrollbar = ttk.Scrollbar(
            table_frame, orient=tk.VERTICAL, command=self.films_tree.yview
        )
        self.films_tree.configure(yscroll=scrollbar.set)

        self.films_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.films_tree.bind("<Double-1>", self.on_table_click)

        self.status = ttk.Label(self.root, text="Выберите «Загрузить»")
        self.status.pack(side=tk.BOTTOM, anchor=tk.W, padx=6, pady=3)
        search_frame = ttk.Frame(self.root, padding=6)
        search_frame.pack(side=tk.BOTTOM, fill=tk.X)

        ttk.Label(search_frame, text="Режиссёр:").pack(side=tk.LEFT, padx=3)
        self.director_combo = ttk.Combobox(
            search_frame,
            values=["Все режиссёры", "Квентин Тарантино", "Кристофер Нолан"],
        )
        self.director_combo.set("Все режиссёры")
        self.director_combo.pack(side=tk.LEFT, padx=3)
        self.director_combo.bind("<<ComboboxSelected>>", self.on_director_select)

        ttk.Label(search_frame, text="Название фильма:").pack(side=tk.LEFT, padx=3)
        self.search_entry = ttk.Entry(search_frame, width=24)
        self.search_entry.pack(side=tk.LEFT, padx=3)

        btn_search = ttk.Button(search_frame, text="Поиск", command=self.on_search)
        btn_search.pack(side=tk.LEFT, padx=6)

    def check_search_text(self, text):
        """
        Проверка строки поискового запроса.
        Raises: EmptySearchError - если строка пустая или равна подсказке.
        """
        text = text.strip()
        if not text or text == "Название фильма":
            raise EmptySearchError()
        return text

    def find_film(self, title):
        """
        Поиск фильма в таблице по названию (или его части).
        Raises: FilmNotFoundError - если подходящий фильм не найден.
        """
        for child in self.films_tree.get_children():
            values = self.films_tree.item(child, "values")
            if title.lower() in values[2].lower():
                return child
        raise FilmNotFoundError(title)

    def get_selected_item(self):
        """
        Возвращает идентификатор первой выделенной строки таблицы.
        Raises: IndexError - стандартное исключение, если строка не выделена.
        """
        return self.films_tree.selection()[0]

    def on_load(self):
        """Загружает фильмы из films.xml в таблицу."""
        try:
            rows = read_xml(FILE)
        except (OSError, ValueError, KeyError, ET.ParseError) as ex:
            messagebox.showerror("Загрузка", str(ex))
            return
        self.films_tree.delete(*self.films_tree.get_children())
        for row in rows:
            self.films_tree.insert("", tk.END, values=row)
        self.btn_save.config(state=tk.NORMAL)
        self.status.config(text="Загружен файл films.xml")

    def on_save(self):
        """Сохраняет текущее содержимое таблицы в films.xml."""
        rows = [self.films_tree.item(item, "values")
                for item in self.films_tree.get_children()]
        if not rows and not messagebox.askyesno(
                "Сохранение", "Очистить файл films.xml?"):
            return
        try:
            save_xml(FILE, rows)
        except OSError as ex:
            messagebox.showerror("Сохранение", str(ex))
            return
        self.status.config(text="Сохранён файл films.xml")

    def on_add(self):
        """Обработчик нажатия кнопки 'Добавить'."""
        self.films_tree.insert(
            "", tk.END, values=("004", "Новый Режиссёр", "Новый Фильм", "В фильмотеке")
        )
        messagebox.showinfo("Добавление", "Добавлен новый фильм.")

    def on_delete(self):
        """
        Обработчик нажатия кнопки 'Удалить'.
        Перехватывает стандартное исключение IndexError.
        """
        try:
            self.get_selected_item()
        except IndexError as ex:
            messagebox.showerror(
                "Удаление",
                f"{type(ex).__name__}: {ex}\n\nВыберите строку для удаления!",
            )
            return
        for item in self.films_tree.selection():
            self.films_tree.delete(item)
        messagebox.showinfo("Удаление", "Запись о фильме удалена.")

    def on_edit(self):
        """
        Обработчик нажатия кнопки 'Редактировать'.
        Перехватывает стандартное исключение IndexError.
        """
        try:
            item = self.get_selected_item()
        except IndexError as ex:
            messagebox.showerror(
                "Редактирование",
                f"{type(ex).__name__}: {ex}\n\nВыберите строку для редактирования!",
            )
            return
        holder = simpledialog.askstring(
            "Редактирование", "Статус / Владелец",
            initialvalue=self.films_tree.set(item, "holder"), parent=self.root
        )
        if holder and holder.strip():
            self.films_tree.set(item, "holder", holder.strip())
            self.status.config(text="Изменения не сохранены")

    def on_search(self):
        """
        Обработчик нажатия кнопки 'Поиск'.
        Перехватывает исключения EmptySearchError и FilmNotFoundError.
        """
        try:
            text = self.check_search_text(self.search_entry.get())
            child = self.find_film(text)
            self.films_tree.selection_set(child)
            messagebox.showinfo("Поиск", f"Фильм по запросу '{text}' найден.")
        except EmptySearchError as ex:
            messagebox.showwarning("EmptySearchError", str(ex))
        except FilmNotFoundError as ex:
            messagebox.showwarning("FilmNotFoundError", str(ex))

    def on_director_select(self, event):
        """
        Слушатель выбора элемента в выпадающем списке режиссёров.
        Выводит сообщение с выбранным режиссёром.
        """
        selected = self.director_combo.get()
        messagebox.showinfo("Выбор списка", f"Выбран режиссёр: {selected}")

    def on_table_click(self, event):
        """Открывает редактирование статуса по двойному щелчку в последнем столбце."""
        item = self.films_tree.identify_row(event.y)
        if item and self.films_tree.identify_column(event.x) == "#4":
            self.films_tree.selection_set(item)
            self.on_edit()
            return "break"


if __name__ == "__main__":
    root = tk.Tk()
    app = FilmLibraryApp(root)
    app.create_interface()
    root.mainloop()
