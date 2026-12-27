"""Shared CRUD for opt-in repositories backed by the native row index."""

from copy import deepcopy

from investing_algorithm_framework.domain import OperationalException


class NativeInMemoryRepository:
    """Keep detached domain models in a run-local Rust index."""

    index_field = None
    model_accepts_id = False
    filters = ()
    not_found = 'Repository record not found'

    def __init__(self):
        try:
            from iaf_confluence_native import InMemoryOrderStore
        except ImportError as exc:
            raise ImportError(
                'This repository requires a native build with '
                'InMemoryOrderStore support'
            ) from exc
        self._store = InMemoryOrderStore()
        self._next_id = 1

    @staticmethod
    def _validate_id(object_id):
        if type(object_id) is not int or not 0 < object_id < (1 << 64):
            raise ValueError('ID must be a positive unsigned 64-bit integer')

    def _get(self, object_id):
        self._validate_id(object_id)
        value = self._store.get(object_id)
        if value is None:
            raise OperationalException(self.not_found)
        return value

    def _index(self, value):
        return str(getattr(value, self.index_field))

    def create(self, data, save=True):
        fields = deepcopy(data)
        object_id = fields.pop('id', None)
        if object_id is None and save:
            object_id = self._next_id
        if object_id is not None:
            self._validate_id(object_id)
        if self.model_accepts_id:
            fields['id'] = object_id
        value = self.model(**fields)
        value.id = object_id
        if not save:
            return value
        if self._store.get(object_id) is not None:
            raise OperationalException(f'ID {object_id} already exists')
        result = self._put(value)
        self._next_id = max(self._next_id, object_id + 1)
        return result

    def _put(self, value):
        result = deepcopy(value)
        self._store.put(value.id, self._index(value), value)
        return result

    def get(self, object_id):
        return deepcopy(self._get(object_id))

    def update(self, object_id, data):
        if 'id' in data:
            raise ValueError('ID cannot be updated')
        value = self.get(object_id)
        value.update(self._normalize(deepcopy(data)))
        return self._put(value)

    def delete(self, object_id):
        value = self.get(object_id)
        self._store.remove(object_id)
        return value

    def _normalize(self, fields):
        return fields

    def _query(self, query_params):
        params = {} if query_params is None else query_params
        unsupported = set(params) - set(self.filters)
        if unsupported:
            raise ValueError(f'Unsupported filters: {sorted(unsupported)}')
        return self._normalize({
            key: value for key, value in params.items() if value is not None
        })

    def _matching(self, filters):
        if 'id' in filters:
            self._validate_id(filters['id'])
            value = self._store.get(filters['id'])
            candidates = () if value is None else (value,)
        else:
            index = filters.get(self.index_field)
            candidates = self._store.select(
                None if index is None else str(index),
            )
        return (value for value in candidates if self._matches(value, filters))

    def _matches(self, value, filters):
        return all(getattr(value, key) == expected
                   for key, expected in filters.items())

    def get_all(self, query_params=None):
        matches = self._matching(self._query(query_params))
        return [deepcopy(value) for value in sorted(
            matches, key=lambda record: record.id,
        )]

    def find(self, query_params):
        if not query_params:
            raise OperationalException('Find requires query parameters')
        matches = self._matching(self._query(query_params))
        value = min(matches, key=lambda record: record.id, default=None)
        if value is None:
            raise OperationalException(self.not_found)
        return deepcopy(value)

    def count(self, query_params=None):
        filters = self._query(query_params)
        if not filters:
            return self._store.count()
        if filters.keys() == {self.index_field}:
            return self._store.count(str(filters[self.index_field]))
        return sum(1 for _ in self._matching(filters))

    def exists(self, query_params):
        filters = self._query(query_params)
        if not filters:
            return self._store.count() > 0
        if filters.keys() == {self.index_field}:
            return self._store.count(str(filters[self.index_field])) > 0
        return next(self._matching(filters), None) is not None
