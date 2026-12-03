import json
from dataclasses import dataclass
from urllib.request import urlopen

USERS_API = "https://users.example.com"


@dataclass(frozen=True)
class User:
    user_id: int
    email: str


def fetch_user(user_id: int) -> User:
    with urlopen(f"{USERS_API}/users/{user_id}") as response:
        payload = json.load(response)
    return User(user_id=payload["id"], email=payload["email"])
