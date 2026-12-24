"""Записи четырёх таблиц почтового отделения."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace


@dataclass
class Record(ABC):
    id: int | None

    def copy(self):
        return replace(self)

    @abstractmethod
    def validate(self):
        """Проверить поля перед сохранением."""


@dataclass
class Carrier(Record):
    name: str
    area: str

    def validate(self):
        if not self.name or not self.area:
            raise ValueError('Укажите ФИО и участок.')


@dataclass
class Client(Record):
    fio: str
    address: str
    carrier_id: int

    def validate(self):
        parts = (self.fio or '').split()
        if len(parts) < 2 or not all(any(c.isalpha() for c in p) for p in parts):
            raise ValueError('Укажите фамилию и имя.')
        if any(c.isdigit() for c in self.fio):
            raise ValueError('В ФИО не должно быть цифр.')
        self.fio = ' '.join(parts)
        self.address = (self.address or '').strip()
        if not self.address or not self.carrier_id:
            raise ValueError('Укажите адрес и почтальона.')


@dataclass
class Publication(Record):
    title: str
    kind: str
    received: int

    def validate(self):
        if not self.title or self.kind not in ('Газета', 'Журнал'):
            raise ValueError('Укажите название и вид издания.')
        if self.received < 0:
            raise ValueError('Поступление не может быть отрицательным.')


@dataclass
class Subscription(Record):
    client_id: int
    publication_id: int
    copies: int

    def validate(self):
        if not self.client_id or not self.publication_id or self.copies < 1:
            raise ValueError('Укажите клиента, издание и хотя бы один экземпляр.')
