from __future__ import annotations

from dataclasses import dataclass

from shareagent.errors import InvalidTransition, PermissionDenied, UnknownTarget
from shareagent.protocol import DeliveryMode, QueueStatus


@dataclass
class Item:
    id: int
    author_id: str
    author: str
    text: str
    mode: DeliveryMode
    status: QueueStatus = QueueStatus.PENDING
    reason: str | None = None


# Prompt queue state machine. Pending items wait for a decision; accepted items
# form the send list in acceptance order. Only the head of the send list is
# ever considered for delivery, so an idle-mode head holds back later items and
# prompts always reach the agent in the order they were accepted.
class PromptQueue:
    def __init__(self) -> None:
        self._items: dict[int, Item] = {}
        self._accepted: list[int] = []
        self._next_id = 1

    def submit(self, author_id: str, author: str, text: str, mode: DeliveryMode) -> Item:
        item = Item(self._next_id, author_id, author, text, mode)
        self._items[item.id] = item
        self._next_id += 1
        return item

    def get(self, item_id: int) -> Item:
        if item_id not in self._items:
            raise UnknownTarget("no such queue item")
        return self._items[item_id]

    def _pending(self, item_id: int) -> Item:
        item = self.get(item_id)
        if item.status is not QueueStatus.PENDING:
            raise InvalidTransition(f"item is {item.status.value}, not pending")
        return item

    def accept(
        self, item_id: int, text: str | None = None, mode: DeliveryMode | None = None
    ) -> Item:
        item = self._pending(item_id)
        item.text = text if text is not None else item.text
        item.mode = mode if mode is not None else item.mode
        item.status = QueueStatus.ACCEPTED
        self._accepted.append(item_id)
        return item

    def reject(self, item_id: int, reason: str | None) -> Item:
        item = self._pending(item_id)
        item.status, item.reason = QueueStatus.REJECTED, reason
        return item

    def withdraw(self, by: str, item_id: int) -> Item:
        item = self._pending(item_id)
        if item.author_id != by:
            raise PermissionDenied("only the author can withdraw")
        item.status = QueueStatus.WITHDRAWN
        return item

    def pending_ids(self) -> list[int]:
        return [i.id for i in self._items.values() if i.status is QueueStatus.PENDING]

    # Position is clamped to the pending list; dicts keep insertion order, so
    # the pending order is rebuilt by re-inserting the pending items.
    def reorder(self, item_id: int, position: int) -> list[int]:
        self._pending(item_id)
        order = [i for i in self.pending_ids() if i != item_id]
        order.insert(min(position, len(order)), item_id)
        pending = {i: self._items.pop(i) for i in order}
        self._items.update(pending)
        return order

    def next_deliverable(self, idle: bool) -> Item | None:
        if not self._accepted:
            return None
        head = self._items[self._accepted[0]]
        if head.mode is DeliveryMode.IDLE and not idle:
            return None
        return head

    def mark_sent(self, item_id: int) -> Item:
        item = self.get(item_id)
        self._accepted.remove(item_id)
        item.status = QueueStatus.SENT
        return item
