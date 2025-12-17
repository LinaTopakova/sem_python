from __future__ import annotations

import pathlib
import os
import sys

from PyQt6 import uic
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (
    QDialog,
    QTableWidgetItem,
    QLabel,
    QWidget,
    QVBoxLayout,
    QMessageBox,
)

from db import RecipeDatabase
from ui_add_recipe import AddRecipeDialog


def resource_path(relative: str) -> str:
    """Путь к ресурсу, работающий и из исходников, и из exe."""
    if hasattr(sys, "_MEIPASS"):
        base = pathlib.Path(sys._MEIPASS)
    else:
        base = pathlib.Path(__file__).resolve().parent
    return str(base / relative)


def norm_path(path: str | None) -> str | None:
    """Превращает относительный путь (resources/...) в абсолютный."""
    if not path:
        return None
    if path.startswith("./resources/"):
        return resource_path(path)
    return path


UI_DETAILS = "./resources/recipe_card.ui"


class RecipeDetailsDialog(QDialog):
    """Диалог просмотра рецепта по форме recipe_card.ui."""

    def __init__(self, db: RecipeDatabase, recipe_id: int, parent=None) -> None:
        super().__init__(parent)

        uic.loadUi(resource_path(UI_DETAILS), self)

        self._db = db
        self._recipe_id = recipe_id
        self._favorite_state: bool = False

        # кэш ингредиентов из БД (для пересчёта по порциям)
        self._ingredients_rows = []

        self.btn_favorite.clicked.connect(self._toggle_favorite)
        self.spin_servings.valueChanged.connect(
            self._recalc_ingredients_for_servings
        )
        self.btn_edit.clicked.connect(self._edit_recipe)
        self.btn_delete.clicked.connect(self._delete_recipe)

        self._load_recipe()

    def _load_recipe(self) -> None:
        row = self._db.get_recipe(self._recipe_id)
        if row is None:
            self.close()
            return

        # базовая шапка
        self.label_title.setText(row["title"])
        self.edit_short_desc.setText(row["description"] or "")

        # безопасно приводим servings к int
        raw_serv = row["servings"]
        try:
            value_int = int(raw_serv) if raw_serv is not None else 1
        except (TypeError, ValueError):
            value_int = 1

        self.spin_servings.blockSignals(True)
        self.spin_servings.setValue(value_int)
        self.spin_servings.blockSignals(False)

        self._favorite_state = bool(row["is_favorite"])
        self._update_favorite_icon()

        # ---------- ИНГРЕДИЕНТЫ ----------
        self._ingredients_rows = self._db.get_ingredients_for_recipe(
            self._recipe_id
        )
        self._fill_ingredients_table()

        # ---------- ШАГИ ПРИГОТОВЛЕНИЯ ----------
        self._fill_steps()

    def _fill_ingredients_table(self) -> None:
        """Заполнить таблицу ингредиентов с учётом текущего числа порций."""
        if not hasattr(self, "table_ingredients"):
            return

        current_serves = self.spin_servings.value() or 1
        self.table_ingredients.setRowCount(len(self._ingredients_rows))

        for r, ing in enumerate(self._ingredients_rows):
            name = ing["name"]
            amount = float(ing["amount"])
            unit = ing["unit"]
            base_serves = int(ing["base_serves"]) or 1

            scaled = amount * current_serves / base_serves
            if abs(scaled - round(scaled)) < 1e-6:
                amount_str = f"{int(round(scaled))} {unit}"
            else:
                amount_str = f"{scaled:.2f} {unit}"

            self.table_ingredients.setItem(r, 0, QTableWidgetItem(name))
            self.table_ingredients.setItem(
                r, 1, QTableWidgetItem(amount_str)
            )

        self.table_ingredients.resizeColumnsToContents()

    def _recalc_ingredients_for_servings(self) -> None:
        self._fill_ingredients_table()

    def _fill_steps(self) -> None:
        """Заполнить блок 'Шаги приготовления' (номер, фото, описание)."""
        if not hasattr(self, "verticalLayout_steps"):
            return

        layout = self.verticalLayout_steps

        # очистка старых виджетов
        while layout.count() > 0:
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        steps = self._db.get_steps_for_recipe(self._recipe_id)

        for step in steps:
            num = step["step_no"]
            text = step["text"]
            photo_rel = step["photo_path"]
            photo_abs = norm_path(photo_rel)

            step_widget = QWidget()
            v = QVBoxLayout(step_widget)
            v.setContentsMargins(0, 0, 16, 16)
            v.setSpacing(6)

            # заголовок "Шаг N"
            lbl_title = QLabel(f"Шаг {num}")
            lbl_title.setStyleSheet("font-weight: bold; font-size: 11pt;")
            v.addWidget(lbl_title)

            # фото шага
            if photo_abs:
                lbl_img = QLabel()
                lbl_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl_img.setMinimumHeight(160)
                pix = QPixmap(photo_abs)
                if not pix.isNull():
                    lbl_img.setPixmap(
                        pix.scaledToWidth(
                            520,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                    )
                v.addWidget(lbl_img)

            # описание
            lbl_text = QLabel(text)
            lbl_text.setWordWrap(True)
            lbl_text.setStyleSheet("font-size: 10pt;")
            v.addWidget(lbl_text)

            layout.addWidget(step_widget)

        layout.addStretch()

    # ---------- избранное ----------

    def _toggle_favorite(self) -> None:
        self._favorite_state = not self._favorite_state
        self._db.set_favorite(self._recipe_id, self._favorite_state)
        self._update_favorite_icon()

    def _update_favorite_icon(self) -> None:
        icon_rel = (
            "./resources/icon/heart_red.png"
            if self._favorite_state
            else "./resources/icon/heart_empty.png"
        )
        self.btn_favorite.setIcon(QIcon(resource_path(icon_rel)))

    # ---------- редактирование / удаление ----------

    def _edit_recipe(self) -> None:
        dialog = AddRecipeDialog(self._db, self, recipe_id=self._recipe_id)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._load_recipe()

    def _delete_recipe(self) -> None:
        answer = QMessageBox.question(
            self,
            "Удалить рецепт",
            "Вы уверены, что хотите удалить этот рецепт?",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        self._db.delete_recipe(self._recipe_id)
        self.accept()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pass
        super().mousePressEvent(event)
