from dataclasses import dataclass
from typing import Any


@dataclass
class CommerceError(Exception):
    status_code: int
    detail: Any

    def __str__(self) -> str:
        return str(self.detail)
