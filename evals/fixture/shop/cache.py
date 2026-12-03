_store: dict[str, bytes | str] = {}


def remember(key: str, value: bytes | str) -> None:
    _store[key] = value


def recall(key: str) -> bytes:
    value: bytes = _store.get(key)
    return value
