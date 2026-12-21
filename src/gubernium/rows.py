"""A list for QML whose rows are moved, changed and taken out one by one, so it animates instead of being rebuilt."""

from PySide6.QtCore import QAbstractListModel, QByteArray, QModelIndex, Qt, Signal


class Rows(QAbstractListModel):
    countChanged = Signal()

    def __init__(self, roles: tuple[str, ...]) -> None:
        super().__init__()
        self.roles, self.rows = roles, []

    def roleNames(self):
        return {Qt.ItemDataRole.UserRole + i: QByteArray(role.encode()) for i, role in enumerate(self.roles)}

    def rowCount(self, parent=QModelIndex()):  # noqa: B008
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.rows):
            return None
        number = role - Qt.ItemDataRole.UserRole
        return self.rows[index.row()].get(self.roles[number], "") if 0 <= number < len(self.roles) else None

    def apply(self, rows: list[dict]) -> None:
        before = len(self.rows)
        wanted = {r["key"] for r in rows}
        for i in reversed(range(len(self.rows))):
            if self.rows[i]["key"] not in wanted:
                self.beginRemoveRows(QModelIndex(), i, i)
                del self.rows[i]
                self.endRemoveRows()
        for i, row in enumerate(rows):
            at = next((j for j in range(i, len(self.rows)) if self.rows[j]["key"] == row["key"]), -1)
            if at < 0:
                self.beginInsertRows(QModelIndex(), i, i)
                self.rows.insert(i, row)
                self.endInsertRows()
                continue
            if at != i:
                self.beginMoveRows(QModelIndex(), at, at, QModelIndex(), i)
                self.rows.insert(i, self.rows.pop(at))
                self.endMoveRows()
            if self.rows[i] != row:
                self.rows[i] = row
                self.dataChanged.emit(self.index(i), self.index(i))
        if len(self.rows) != before:
            self.countChanged.emit()
