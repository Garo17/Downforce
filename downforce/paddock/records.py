"""Strict JSON records for nested campaign files. All types are declared by the game."""

import math
from dataclasses import fields, is_dataclass
from functools import cache
from types import UnionType
from typing import get_args, get_origin, get_type_hints


def require(test, message="Invalid campaign record."):
    if not test:
        raise ValueError(message)


@cache
def schema(cls):
    types = get_type_hints(cls)
    return {f.name: types[f.name] for f in fields(cls) if f.init}


def load(cls, payload):
    """Reject unexpected fields, nulls and bool-as-int values before binding live cars."""
    if cls is float:
        require(type(payload) in (int, float) and math.isfinite(payload))
        return float(payload)
    if cls in (int, bool, str):
        require(type(payload) is cls)
        if cls is str:
            require(len(payload) <= 2048 and all(c >= " " for c in payload))
        if cls is int:
            require(abs(payload) < 2**64)
        return payload
    origin = get_origin(cls)
    if origin is UnionType:
        sub, nullable = get_args(cls)
        if nullable is not type(None):
            raise TypeError("Only optional fields are supported")
        return None if payload is None else load(sub, payload)
    if origin is list:
        item, = get_args(cls)
        require(type(payload) is list and len(payload) <= 100000)
        return [load(item, value) for value in payload]
    if origin is dict:
        key, item = get_args(cls)
        require(type(payload) is dict and len(payload) <= 100000)
        return {load(key, k): load(item, v) for k, v in payload.items()}
    if not is_dataclass(cls):
        raise TypeError(f"Unsupported field {cls}")
    columns = schema(cls)
    require(type(payload) is dict and payload.keys() == columns.keys(), f"Invalid {cls.__name__} fields.")
    obj = cls(**{key: load(kind, payload[key]) for key, kind in columns.items()})
    if hasattr(obj, "validate"):
        obj.validate()
    return obj


def whole(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def label(value, limit=32):
    return isinstance(value, str) and 0 < len(value) <= limit and value.strip() == value and value.isprintable()
