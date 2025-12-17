from __future__ import annotations

import pathlib
import os
import sys
from typing import Optional

from PyQt6 import uic
from PyQt6.QtCore import Qt, QTime
from PyQt6.QtGui import QKeySequence, QAction, QPixmap
from PyQt6.QtWidgets import (
    QMainWindow,
    QMessageBox,
    QListWidgetItem,
    QDialogButtonBox,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QComboBox,
    QSpinBox,
    QDialog,
    QTimeEdit,
    QWidget,
)

from db import RecipeDatabase
from ui_add_recipe import AddRecipeDialog
from ui_recipe_details import RecipeDetailsDialog


def resource_path(relative: str) -> str:
    """Путь к ресурсу, работающий и из исходников, и из exe."""
    if hasattr(sys, "_MEIPASS"):
        base = pathlib.Path(sys._MEIPASS)
    else:
        base = pathlib.Path(__file__).resolve().parent
    return str(base / relative)


def norm_path(path: str | None) -> str | None:
    """Превращает относительный путь из БД (resources/...) в абсолютный."""
    if not path:
        return None
    if path.startswith("./resources/"):
        return resource_path(path)
    return path


UI_MAIN = "./resources/main_window.ui"


class RecipeCard(QWidget):
    """Карточка рецепта: фото, название, строка с временем и сложностью."""

    def __init__(
        self,
        title: str,
        cover_path: str | None,
        total_time: Optional[int],
        difficulty: Optional[str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self.setMinimumWidth(820)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 16, 0, 16)

        frame = QWidget(self)
        frame_layout = QVBoxLayout(frame)
        frame_layout.setContentsMargins(16, 16, 16, 16)
        frame_layout.setSpacing(10)

        # большое фото
        self.label_image = QLabel()
        self.label_image.setFixedSize(720, 480)
        self.label_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_image.setStyleSheet(
            "background-color: #dde7f7; border-radius: 10px;"
        )

        if cover_path:
            pix = QPixmap(cover_path)
            if not pix.isNull():
                self.label_image.setPixmap(
                    pix.scaled(
                        self.label_image.size(),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )

        frame_layout.addWidget(
            self.label_image, alignment=Qt.AlignmentFlag.AlignCenter
        )

        # название
        self.label_title = QLabel(title)
        self.label_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_title.setStyleSheet(
            "font-weight: bold; padding-top: 8px; "
            "padding-bottom: 4px; font-size: 16pt;"
        )
        frame_layout.addWidget(self.label_title)

        # строка «время и сложность»
        info_layout = QHBoxLayout()
        info_layout.setContentsMargins(0, 0, 0, 0)
        info_layout.setSpacing(12)

        time_text = "Время: —" if total_time is None else f"Время: {total_time} мин"
        self.label_time = QLabel(time_text)
        self.label_time.setStyleSheet("font-size: 10pt; color: #555;")

        diff_text = difficulty or "Не указана"
        self.label_difficulty = QLabel(f"Сложность: {diff_text}")
        self.label_difficulty.setStyleSheet("font-size: 10pt; color: #555;")

        info_layout.addWidget(self.label_time)
        info_layout.addWidget(self.label_difficulty)

        frame_layout.addLayout(info_layout)

        main_layout.addWidget(frame, alignment=Qt.AlignmentFlag.AlignHCenter)


class MainWindow(QMainWindow):
    """Главное окно: каталог рецептов + план недели."""

    def __init__(self, db: RecipeDatabase) -> None:
        super().__init__()

        uic.loadUi(resource_path(UI_MAIN), self)

        self._db = db

        self._create_actions()
        self._connect_signals()
        self._init_filter_widgets()
        self._load_categories()
        self._load_recipes()
        self._load_week_plan_lists()

    # ---------- меню / действия ----------

    def _create_actions(self) -> None:
        self.action_new_recipe = QAction("Новый рецепт", self)
        self.action_new_recipe.setShortcut(QKeySequence("Ctrl+N"))
        self.action_new_recipe.triggered.connect(self._add_recipe)
        self.addAction(self.action_new_recipe)

    def _connect_signals(self) -> None:
        # каталог
        self.list_categories.itemSelectionChanged.connect(
            self._on_category_changed
        )
        self.list_categories.itemDoubleClicked.connect(
            self._on_category_double_clicked
        )

        self.btn_submit_recipe.clicked.connect(self._add_recipe)
        self.btn_search.clicked.connect(self._search)
        self.check_only_favorites.stateChanged.connect(
            lambda _: self._load_recipes()
        )

        self.btn_reset_filters.clicked.connect(self._reset_filters)
        self.combo_filter_time.currentIndexChanged.connect(
            lambda _: self._load_recipes()
        )
        self.combo_filter_difficulty.currentIndexChanged.connect(
            lambda _: self._load_recipes()
        )
        self.combo_filter_main_ingredient.currentIndexChanged.connect(
            lambda _: self._load_recipes()
        )
        self.combo_sort_by.currentIndexChanged.connect(
            lambda _: self._load_recipes()
        )

        self.tabWidget.currentChanged.connect(self._on_tab_changed)

        # план недели
        self.btn_add_mon.clicked.connect(
            lambda: self._add_plan_item_for_day("mon")
        )
        self.btn_add_tue.clicked.connect(
            lambda: self._add_plan_item_for_day("tue")
        )
        self.btn_add_wed.clicked.connect(
            lambda: self._add_plan_item_for_day("wed")
        )
        self.btn_add_thu.clicked.connect(
            lambda: self._add_plan_item_for_day("thu")
        )
        self.btn_add_fri.clicked.connect(
            lambda: self._add_plan_item_for_day("fri")
        )
        self.btn_add_sat.clicked.connect(
            lambda: self._add_plan_item_for_day("sat")
        )
        self.btn_add_sun.clicked.connect(
            lambda: self._add_plan_item_for_day("sun")
        )

        self.list_plan_mon.itemDoubleClicked.connect(
            lambda item: self._open_plan_item(item)
        )
        self.list_plan_tue.itemDoubleClicked.connect(
            lambda item: self._open_plan_item(item)
        )
        self.list_plan_wed.itemDoubleClicked.connect(
            lambda item: self._open_plan_item(item)
        )
        self.list_plan_thu.itemDoubleClicked.connect(
            lambda item: self._open_plan_item(item)
        )
        self.list_plan_fri.itemDoubleClicked.connect(
            lambda item: self._open_plan_item(item)
        )
        self.list_plan_sat.itemDoubleClicked.connect(
            lambda item: self._open_plan_item(item)
        )
        self.list_plan_sun.itemDoubleClicked.connect(
            lambda item: self._open_plan_item(item)
        )

        if hasattr(self, "btn_clear_week"):
            self.btn_clear_week.clicked.connect(self._clear_full_week_plan)

    # ---------- фильтры ----------

    def _init_filter_widgets(self) -> None:
        self.combo_filter_time.clear()
        self.combo_filter_time.addItem("Все")
        self.combo_filter_time.addItem("До 30 мин")
        self.combo_filter_time.addItem("До 60 мин")
        self.combo_filter_time.addItem("Более 60 мин")

        self.combo_filter_difficulty.clear()
        self.combo_filter_difficulty.addItem("Все")
        self.combo_filter_difficulty.addItem("Легкий")
        self.combo_filter_difficulty.addItem("Средний")
        self.combo_filter_difficulty.addItem("Сложный")

        self.combo_filter_main_ingredient.clear()
        self.combo_filter_main_ingredient.addItem("Все")

        self.combo_sort_by.clear()
        self.combo_sort_by.addItem("По дате")
        self.combo_sort_by.addItem("Время")
        self.combo_sort_by.addItem("Сложность")

    # ---------- категории и рецепты ----------

    def _load_categories(self) -> None:
        self.list_categories.clear()
        for row in self._db.get_categories():
            item = QListWidgetItem(row["name"])
            item.setData(Qt.ItemDataRole.UserRole, row["id"])
            self.list_categories.addItem(item)

        if self.list_categories.count() > 0:
            self.list_categories.setCurrentRow(0)

    def _current_category_id(self) -> Optional[int]:
        item = self.list_categories.currentItem()
        if item is None:
            return None
        return item.data(Qt.ItemDataRole.UserRole)

    def _load_recipes(self) -> None:
        category_id = self._current_category_id()
        if category_id is None or category_id == 1:
            recipes = self._db.get_all_recipes()
        else:
            recipes = self._db.get_recipes_by_category(category_id)

        time_filter = self.combo_filter_time.currentIndex()
        difficulty_filter = self.combo_filter_difficulty.currentText()
        only_fav = self.check_only_favorites.isChecked()
        sort_mode = self.combo_sort_by.currentIndex()

        recipes = self._db.filter_and_sort_recipes(
            recipes,
            time_filter_index=time_filter,
            difficulty_text=difficulty_filter,
            only_favorites=only_fav,
            sort_mode_index=sort_mode,
        )

        layout = self.verticalLayout_cards
        while layout.count() > 1:
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        for row in recipes:
            keys = set(row.keys())
            cover = (
                row["cover_photo_path"]
                if "cover_photo_path" in keys
                else None
            )
            cover = norm_path(cover)
            total_time = (
                row["total_time"] if "total_time" in keys else None
            )
            difficulty = (
                row["difficulty"] if "difficulty" in keys else None
            )

            card = RecipeCard(
                row["title"],
                cover,
                total_time,
                difficulty,
                self,
            )
            card.setProperty("recipe_id", row["id"])
            card.mousePressEvent = (
                lambda event, c=card: self._open_recipe_from_card(event, c)
            )
            layout.insertWidget(layout.count() - 1, card)

    def _open_recipe_from_card(self, event, card: QWidget) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        recipe_id = card.property("recipe_id")
        if recipe_id is None:
            return
        dialog = RecipeDetailsDialog(self._db, recipe_id, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._load_recipes()
            self._load_week_plan_lists()

    # ---------- план недели ----------

    def _get_day_list_widget(self, day_key: str):
        mapping = {
            "mon": self.list_plan_mon,
            "tue": self.list_plan_tue,
            "wed": self.list_plan_wed,
            "thu": self.list_plan_thu,
            "fri": self.list_plan_fri,
            "sat": self.list_plan_sat,
            "sun": self.list_plan_sun,
        }
        return mapping[day_key]

    def _load_week_plan_lists(self) -> None:
        for day in ("mon", "tue", "wed", "thu", "fri", "sat", "sun"):
            lst = self._get_day_list_widget(day)
            lst.clear()
            rows = self._db.get_week_plan_for_day(day)
            for row in rows:
                title = row["title"]
                clock = row["planned_clock"]
                text = f"{clock} — {title}" if clock else title
                item = QListWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, row["id"])
                item.setData(
                    Qt.ItemDataRole.UserRole + 1, row["recipe_id"]
                )
                lst.addItem(item)
            lst.sortItems()

    def _add_plan_item_for_day(self, day_key: str) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Добавить блюдо")
        vbox = QVBoxLayout(dialog)

        # выбор рецепта
        row_recipe = QHBoxLayout()
        row_recipe.addWidget(QLabel("Рецепт:"))
        combo = QComboBox(dialog)
        recipes = self._db.get_all_recipes()
        for row in recipes:
            combo.addItem(row["title"], row["id"])
        row_recipe.addWidget(combo)
        vbox.addLayout(row_recipe)

        # время
        row_clock = QHBoxLayout()
        row_clock.addWidget(QLabel("Время (часы:минуты):"))
        time_edit = QTimeEdit(dialog)
        time_edit.setDisplayFormat("HH:mm")
        time_edit.setTime(QTime.currentTime())
        row_clock.addWidget(time_edit)
        vbox.addLayout(row_clock)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel,
            parent=dialog,
        )
        vbox.addWidget(buttons)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        recipe_id = combo.currentData()
        planned_clock = time_edit.time().toString("HH:mm")
        planned_time = None

        wp_id = self._db.add_week_plan_item(
            day_key, recipe_id, planned_time, planned_clock
        )

        lst = self._get_day_list_widget(day_key)
        title = combo.currentText()
        text = f"{planned_clock} — {title}"
        item = QListWidgetItem(text)
        item.setData(Qt.ItemDataRole.UserRole, wp_id)
        item.setData(Qt.ItemDataRole.UserRole + 1, recipe_id)
        lst.addItem(item)
        lst.sortItems()

    def _open_plan_item(self, item: QListWidgetItem) -> None:
        wp_id = item.data(Qt.ItemDataRole.UserRole)
        recipe_id = item.data(Qt.ItemDataRole.UserRole + 1)
        if recipe_id is None or wp_id is None:
            return

        msg = QMessageBox(self)
        msg.setWindowTitle("Действие с блюдом")
        msg.setText("Что сделать с выбранным блюдом?")

        open_btn = msg.addButton(
            "Открыть рецепт", QMessageBox.ButtonRole.AcceptRole
        )
        delete_btn = msg.addButton(
            "Удалить из плана", QMessageBox.ButtonRole.DestructiveRole
        )
        msg.addButton("Отмена", QMessageBox.ButtonRole.RejectRole)

        msg.exec()
        clicked = msg.clickedButton()

        if clicked is open_btn:
            dialog = RecipeDetailsDialog(self._db, recipe_id, self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self._load_recipes()
                self._load_week_plan_lists()
        elif clicked is delete_btn:
            self._db.delete_week_plan_item(wp_id)
            lst = item.listWidget()
            row = lst.row(item)
            lst.takeItem(row)

    def _clear_full_week_plan(self) -> None:
        answer = QMessageBox.question(
            self,
            "Очистить план недели",
            "Удалить все блюда из плана недели?",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        for day in ("mon", "tue", "wed", "thu", "fri", "sat", "sun"):
            self._db.clear_week_plan_for_day(day)
        self._load_week_plan_lists()

    # ---------- действия пользователя ----------

    def _on_tab_changed(self, index: int) -> None:
        if index == 1:
            self._load_week_plan_lists()

    def _reset_filters(self) -> None:
        self.combo_filter_time.setCurrentIndex(0)
        self.combo_filter_difficulty.setCurrentIndex(0)
        self.combo_filter_main_ingredient.setCurrentIndex(0)
        self.combo_sort_by.setCurrentIndex(0)
        self.check_only_favorites.setChecked(False)
        self._load_recipes()

    def _on_category_changed(self) -> None:
        self._load_recipes()

    def _on_category_double_clicked(self) -> None:
        self._load_recipes()

    def _add_recipe(self) -> None:
        dialog = AddRecipeDialog(self._db, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._load_recipes()
            self._load_week_plan_lists()

    def _search(self) -> None:
        text = self.edit_search.text().strip()
        if not text:
            self._load_recipes()
            return

        recipes = self._db.search_recipes(text)

        layout = self.verticalLayout_cards
        while layout.count() > 1:
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        for row in recipes:
            keys = set(row.keys())
            cover = (
                row["cover_photo_path"]
                if "cover_photo_path" in keys
                else None
            )
            cover = norm_path(cover)
            total_time = (
                row["total_time"] if "total_time" in keys else None
            )
            difficulty = (
                row["difficulty"] if "difficulty" in keys else None
            )

            card = RecipeCard(
                row["title"],
                cover,
                total_time,
                difficulty,
                self,
            )
            card.setProperty("recipe_id", row["id"])
            card.mousePressEvent = (
                lambda event, c=card: self._open_recipe_from_card(event, c)
            )
            layout.insertWidget(layout.count() - 1, card)

    # ---------- клавиатура и мышь ----------

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_F5:
            self._load_recipes()
            return
        if event.matches(QKeySequence.StandardKey.Find):
            self.edit_search.setFocus()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.MiddleButton:
            QMessageBox.information(
                self,
                "Инфо",
                "Средняя кнопка мыши в окне каталога.",
            )
        super().mousePressEvent(event)
