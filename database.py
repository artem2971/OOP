"""Хранение записей и выборки по заданию № 4."""
import sqlite3
from contextlib import closing
from dataclasses import astuple, fields
from pathlib import Path
from models import Carrier, Client, Publication, Subscription

TABLES = {Carrier: 'carriers', Client: 'clients',
          Publication: 'publications', Subscription: 'subscriptions'}


class Database:
    __conn = None

    def __init__(self, path, odbc=False):
        path = Path(path).resolve()
        with closing(sqlite3.connect(path)) as conn:
            columns = [r[1] for r in conn.execute('PRAGMA table_info(clients)')]
            if not columns:
                schema = Path(__file__).with_name('schema.sql')
                conn.executescript(schema.read_text('utf-8'))
            elif columns == ['id', 'name', 'address', 'carrier_id']:
                # Сохраняем коды клиентов и ссылки на них в подписках.
                conn.execute('ALTER TABLE clients RENAME COLUMN name TO fio')
            elif 'fio' not in columns:
                raise RuntimeError('Неизвестная структура таблицы clients.')
        if odbc:
            import pyodbc
            self.error = pyodbc.Error
            dsn = f'DRIVER={{SQLite3 ODBC Driver}};Database={path};FKSupport=1;'
            self.__conn = pyodbc.connect(dsn, autocommit=True)
        else:
            self.error = sqlite3.Error
            self.__conn = sqlite3.connect(path, isolation_level=None)
        self.query('PRAGMA foreign_keys = ON')
        if int(self.query('PRAGMA foreign_keys')[0][0]) != 1:
            raise RuntimeError('Не включена проверка внешних ключей.')

    def close(self):
        if self.__conn is not None:
            self.__conn.close()
            self.__conn = None

    def __del__(self):
        self.close()

    def query(self, sql, args=()):
        cursor = self.__conn.cursor()
        try:
            cursor.execute(sql, args)
            return cursor.fetchall() if cursor.description else []
        finally:
            cursor.close()

    def records(self, model):
        names = ', '.join(f.name for f in fields(model))
        rows = self.query(f'SELECT {names} FROM {TABLES[model]} ORDER BY id')
        return [model(*row) for row in rows]

    def save(self, item):
        item.validate()
        # Названия берём из модели, значения передаём через параметры.
        table = TABLES[type(item)]
        names = [f.name for f in fields(item)][1:]
        values = astuple(item)[1:]
        if item.id is None:
            marks = ', '.join('?' for name in names)
            sql = f"INSERT INTO {table} ({', '.join(names)}) VALUES ({marks})"
        else:
            pairs = ', '.join(name + ' = ?' for name in names)
            sql = f'UPDATE {table} SET {pairs} WHERE id = ?'
            values += (item.id,)
        self.query(sql, values)

    def delete(self, item):
        table = TABLES[type(item)]
        self.query(f'DELETE FROM {table} WHERE id = ?', (item.id,))

    def subscribers(self, publication_id):
        return self.query("""
            SELECT c.fio, c.address, s.copies
            FROM subscriptions s JOIN clients c ON c.id = s.client_id
            WHERE s.publication_id = ? ORDER BY c.fio, c.address
        """, (publication_id,))

    def route(self, carrier_id):
        return self.query("""
            SELECT c.address, c.fio, p.title, s.copies
            FROM clients c JOIN subscriptions s ON c.id = s.client_id
            JOIN publications p ON p.id = s.publication_id
            WHERE c.carrier_id = ? ORDER BY c.address, c.fio, p.title
        """, (carrier_id,))
