"""Модульный пакет фабрики Word-таблиц (100% совместимый фасад TableFactory)."""
from engine.builders.table_factory.base import BaseTableFactory
from engine.builders.table_factory.list_tables import ListTablesMixin
from engine.builders.table_factory.passport_tables import PassportTablesMixin


class TableFactory(PassportTablesMixin, ListTablesMixin, BaseTableFactory):
    """Фабрика безопасной генерации OOXML-таблиц для всех типов документов Callidus."""


__all__ = ["TableFactory"]
