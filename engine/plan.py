"""「下一步」的計畫：新的 phase、phase_data，以及寫入成功後要執行一次的副作用。"""
from dataclasses import dataclass
from typing import Callable


@dataclass
class Plan:
    phase: str
    phase_data: dict
    after: Callable[[dict], None] | None = None  # 寫入成功後執行一次（拿到寫入後的 room）
