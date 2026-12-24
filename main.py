"""Оконное приложение для работника почты."""
import sys
import tkinter as tk
from dataclasses import fields
from pathlib import Path
from tkinter import ttk, messagebox
from database import Database
from models import Carrier, Client, Publication, Subscription

# Заголовки полей следуют в том же порядке, что и в моделях.
FORMS = {
    Carrier: ('Почтальоны', 'ФИО', 'Участок'),
    Client: ('Клиенты', 'ФИО клиента', 'Адрес', 'Почтальон'),
    Publication: ('Издания', 'Название', 'Вид', 'Поступило, экз.'),
    Subscription: ('Подписки', 'Клиент (ФИО и адрес)', 'Издание', 'Экземпляров')
}

WIDTHS = {'ФИО клиента': 295, 'Адрес': 255, 'Почтальон': 245,
          'Клиент (ФИО и адрес)': 500, 'Издание': 180, 'Экземпляров': 130}


def options(db, name):
    """Связываем ключи в базе с понятными оператору надписями."""
    if name == 'carrier_id':
        return {p.id: f'{p.name} (уч. {p.area})' for p in db.records(Carrier)}
    if name == 'client_id':
        return {c.id: f'{c.fio}, {c.address}' for c in db.records(Client)}
    if name == 'publication_id':
        return {p.id: p.title for p in db.records(Publication)}
    if name == 'kind':
        return {'Газета': 'Газета', 'Журнал': 'Журнал'}
    return None


class Editor(tk.Toplevel):
    def __init__(self, app, item=None):
        super().__init__(app)
        self.app = app
        self.draft = item.copy() if item else None
        self.inputs = {}
        if app.model is Client:
            self.title('Карточка клиента')
        else:
            self.title('Изменить' if item else 'Добавить')
        self.transient(app)
        self.resizable(False, False)
        self.grab_set()
        for name, label in zip(app.names, app.headers):
            ttk.Label(self, text=label).pack(anchor='w', padx=14, pady=(8, 2))
            choices = app.choices[name]
            value = getattr(item, name) if item else ''
            if choices is None:
                box = ttk.Entry(self, width=48)
                box.insert(0, str(value))
            else:
                width = 64 if name == 'client_id' else 46
                box = ttk.Combobox(self, values=list(choices.values()),
                                   state='readonly', width=width)
                if item:
                    box.current(list(choices).index(value))
            box.pack(fill='x', padx=14)
            self.inputs[name] = box
        ttk.Button(self, text='Сохранить', command=self.submit).pack(
            side='left', padx=14, pady=14)
        ttk.Button(self, text='Отмена', command=self.destroy).pack(
            side='right', padx=14)

    def submit(self):
        values = {}
        try:
            for name, box in self.inputs.items():
                choices = self.app.choices[name]
                value = box.get().strip()
                if choices is not None:
                    if box.current() < 0:
                        raise ValueError('Выберите значение из списка.')
                    value = list(choices)[box.current()]
                elif name in ('copies', 'received'):
                    if not value.isdecimal() or len(value) > 9:
                        raise ValueError('Введите целое число до девяти цифр.')
                    value = int(value)
                values[name] = value
            if self.draft:
                item = self.draft
                for name, value in values.items():
                    setattr(item, name, value)
            else:
                item = self.app.model(None, **values)
            self.app.db.save(item)
        except ValueError as error:
            messagebox.showwarning('Ввод данных', str(error), parent=self)
            return
        except self.app.db.error as error:
            text = str(error)
            if 'unique' in text.lower():
                text = 'Такая запись уже есть.'
            messagebox.showerror('Ошибка записи', text, parent=self)
            return
        self.destroy()
        self.app.show(self.app.model)


class App(tk.Tk):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.title('Почта. Учёт подписок')
        self.geometry('920x450')
        self.minsize(800, 360)
        menu = ttk.Frame(self)
        menu.pack(fill='x', padx=10, pady=10)
        for model, titles in FORMS.items():
            button = ttk.Button(menu, text=titles[0],
                                command=lambda m=model: self.show(m))
            button.pack(side='left', expand=True, fill='x')
        for label in ('Подписчики', 'Доставка'):
            button = ttk.Button(menu, text=label,
                                command=lambda t=label: self.report(t))
            button.pack(side='left', expand=True, fill='x')
        self.panel = ttk.Frame(self)
        self.panel.pack(fill='x', padx=10, pady=5)
        self.tree = ttk.Treeview(self, show='headings', selectmode='browse')
        for axis, side in [('x', 'bottom'), ('y', 'right')]:
            direction = 'horizontal' if axis == 'x' else 'vertical'
            bar = ttk.Scrollbar(self, orient=direction,
                                command=getattr(self.tree, axis + 'view'))
            bar.pack(side=side, fill=axis)
            self.tree.configure(**{axis + 'scrollcommand': bar.set})
        self.tree.pack(fill='both', expand=True, padx=10, pady=8)
        self.show(Client)

    def prepare(self, title, headers):
        for widget in self.panel.winfo_children():
            widget.destroy()
        ttk.Label(self.panel, text=title).pack(side='left', padx=5)
        self.tree.delete(*self.tree.get_children())
        self.tree.configure(columns=headers)
        for label in headers:
            self.tree.heading(label, text=label)
            size = WIDTHS.get(label, 155)
            self.tree.column(label, width=size, minwidth=size)

    def show(self, model):
        self.model = model
        title, *self.headers = FORMS[model]
        self.prepare(title, self.headers)
        self.names = [f.name for f in fields(model)][1:]
        self.choices = {n: options(self.db, n) for n in self.names}
        self.items = self.db.records(model)
        for index, item in enumerate(self.items):
            row = []
            for name in self.names:
                value = getattr(item, name)
                row.append((self.choices[name] or {}).get(value, value))
            self.tree.insert('', 'end', iid=str(index), values=row)
        for label in ('Добавить', 'Изменить', 'Удалить'):
            button = ttk.Button(self.panel, text=label,
                                command=lambda t=label: self.edit(t))
            button.pack(side='left', padx=4)

    def edit(self, action):
        if action == 'Добавить':
            if any(v == {} for v in self.choices.values()):
                messagebox.showinfo('Ввод', 'Сначала заполните справочники.')
                return
            Editor(self)
            return
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo('Выбор', 'Выберите строку.')
            return
        item = self.items[int(selected[0])]
        if action == 'Изменить':
            Editor(self, item)
        elif messagebox.askyesno('Удаление', 'Удалить запись?'):
            try:
                self.db.delete(item)
                self.show(self.model)
            except self.db.error as error:
                text = str(error)
                if 'foreign key' in text.lower():
                    text = 'Запись используется.'
                messagebox.showerror('Удаление', text)

    def report(self, title):
        if title == 'Подписчики':
            choices = options(self.db, 'publication_id')
            method = self.db.subscribers
            headers = ('ФИО клиента', 'Адрес', 'Экземпляров')
        else:
            choices = options(self.db, 'carrier_id')
            method = self.db.route
            headers = ('Адрес', 'ФИО клиента', 'Издание', 'Экземпляров')
        self.prepare(title, headers)
        box = ttk.Combobox(self.panel, values=list(choices.values()),
                           width=42, state='readonly')
        box.pack(side='left', padx=8)

        def refresh(event=None):
            self.tree.delete(*self.tree.get_children())
            key = list(choices)[box.current()]
            for row in method(key):
                self.tree.insert('', 'end', values=tuple(row))

        box.bind('<<ComboboxSelected>>', refresh)
        if choices:
            box.current(0)
            refresh()


if __name__ == '__main__':
    try:
        db = Database(Path(__file__).with_name('post.db'), '--odbc' in sys.argv)
    except Exception as error:
        messagebox.showerror('Не удалось открыть базу', str(error))
    else:
        try:
            App(db).mainloop()
        finally:
            db.close()
