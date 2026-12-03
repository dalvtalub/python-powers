from dataclasses import dataclass


@dataclass(frozen=True)
class Delivery:
    user_id: int
    text: str
    channel: str


SENT: list[Delivery] = []


def deliver(delivery: Delivery) -> None:
    SENT.append(delivery)
