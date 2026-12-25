"""Dockable outline panel built from the headings of the rendered document."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDockWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget


class OutlineDock(QDockWidget):
    """Shows a navigable heading tree; selecting an item jumps to its HTML anchor."""

    def __init__(self, parent=None, on_select=None):
        super().__init__("大纲", parent)
        self.setObjectName("OutlineDock")
        self.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea)
        self.setMinimumWidth(200)
        self.on_select = on_select

        container = QWidget(self)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(4, 4, 4, 4)
        self.tree = QTreeWidget(container)
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(16)
        self.tree.setUniformRowHeights(False)
        self.tree.itemClicked.connect(self._item_clicked)
        layout.addWidget(self.tree)
        self.setWidget(container)

    def _item_clicked(self, item, _column):
        heading = item.data(0, Qt.ItemDataRole.UserRole)
        if heading and self.on_select:
            self.on_select(heading)

    def _iter_items(self, parent=None):
        if parent is None:
            count = self.tree.topLevelItemCount()
            get = self.tree.topLevelItem
        else:
            count = parent.childCount()
            get = parent.child
        for i in range(count):
            item = get(i)
            yield item
            yield from self._iter_items(item)

    def select_by_heading(self, heading):
        if not heading:
            return
        for item in self._iter_items():
            data = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(data, dict) and (
                data.get("id") == heading.get("id")
                and data.get("text") == heading.get("text")
            ):
                self.tree.setCurrentItem(item)
                return

    def set_headings(self, headings):
        """Populate the tree from renderer.extract_headings() output."""
        self.tree.clear()
        if not headings:
            placeholder = QTreeWidgetItem(["（文档无标题）"])
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            self.tree.addTopLevelItem(placeholder)
            return

        stack = []
        for heading in headings:
            item = QTreeWidgetItem([heading["text"]])
            item.setData(0, Qt.ItemDataRole.UserRole, heading)
            item.setToolTip(0, heading["text"])
            while stack and stack[-1][0] >= heading["level"]:
                stack.pop()
            if stack:
                stack[-1][1].addChild(item)
            else:
                self.tree.addTopLevelItem(item)
            stack.append((heading["level"], item))
        self.tree.expandAll()
