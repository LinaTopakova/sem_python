from __future__ import annotations

import pathlib
import os
import sys
import re
from typing import Optional

from PyQt6 import uic
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QDialog,
    QMessageBox,
    QLabel,
    QVBoxLayout,
    QHBoxLayout,
    QTextEdit,
    QPushButton,
    QFileDialog,
    QWidget,
    QTableWidgetItem,
    QMenu,
)

from db import RecipeDatabase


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


def make_relative_image(path: str | None) -> str | None:
    """
    При выборе изображения:
    - копирует/переносит файл в resources/images/
    - возвращает относительный путь 'resources/images/имя'
    """
    if not path:
        return None

    src = pathlib.Path(path)
    images_dir = pathlib.Path(resource_path("./resources/images"))
    images_dir.mkdir(parents=True, exist_ok=True)

    target = images_dir / src.name
    if src.resolve() != target.resolve():
        # можно заменить на shutil.copy2, если не хочется перемещать
        try:
            src.replace(target)
        except OSError:
            # если не удалось переместить (нет прав и т.п.) — просто используем исходный путь
            return str(src)

    return f"./resources/images/{target.name}"


UI_ADD_RECIPE = "./resources/add_recipe.ui"


class StepEditorDialog(QDialog):
    """Мини‑диалог для одного шага: фото + текст."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self.setWindowTitle("Шаг приготовления")
        self._photo_path: Optional[str] = None

        # компактные габариты
        self.resize(600, 450)
        self.setMinimumSize(600, 450)

        layout = QVBoxLayout(self)

        self.label_image = QLabel("Фото не выбрано")
        self.label_image.setMinimumHeight(250)
        self.label_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_image.setScaledContents(False)
        layout.addWidget(self.label_image)

        row = QHBoxLayout()
        btn_choose = QPushButton("Выбрать фото")
        btn_choose.clicked.connect(self._choose_photo)
        row.addWidget(btn_choose)
        row.addStretch(1)
        layout.addLayout(row)

        layout.addWidget(QLabel("Описание шага:"))
        self.edit_text = QTextEdit()
        layout.addWidget(self.edit_text)

        btns = QHBoxLayout()
        btns.addStretch(1)
        btn_ok = QPushButton("OK")
        btn_cancel = QPushButton("Отмена")
        btn_ok.clicked.connect(self.accept)
        btn_cancel.clicked.connect(self.reject)
        btns.addWidget(btn_ok)
        btns.addWidget(btn_cancel)
        layout.addLayout(btns)

    def _choose_photo(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите фото шага",
            "",
            "Изображения (*.png *.jpg *.jpeg *.bmp)",
        )
        if path:
            self._photo_path = path
            pix = QPixmap(path)
            if not pix.isNull():
                scaled = pix.scaledToWidth(
                    500, Qt.TransformationMode.SmoothTransformation
                )
                self.label_image.setPixmap(scaled)

    def get_data(self) -> tuple[Optional[str], str]:
        return self._photo_path, self.edit_text.toPlainText().strip()


class ClickableStepWidget(QWidget):
    """Контейнер шага, кликается ЛКМ и сам находит свой индекс в layout."""

    def __init__(self, parent_dialog: "AddRecipeDialog", *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._parent_dialog = parent_dialog

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            parent = self.parentWidget()
            layout = parent.layout() if parent else None
            if layout is not None:
                for i in range(layout.count()):
                    if layout.itemAt(i).widget() is self:
                        self._parent_dialog.on_step_clicked(i)
                        break
        super().mousePressEvent(event)


class AddRecipeDialog(QDialog):
    """Диалог для добавления и редактирования рецепта."""

    def __init__(
        self,
        db: RecipeDatabase,
        parent=None,
        recipe_id: Optional[int] = None,
    ) -> None:
        super().__init__(parent)

        uic.loadUi(resource_path(UI_ADD_RECIPE), self)

        self._db = db
        self._recipe_id = recipe_id

        # список шагов: (photo_path_rel, text)
        self._steps: list[tuple[Optional[str], str]] = []
        self._cover_photo_path: Optional[str] = None
        self._current_step_index: int = -1

        self.btn_save.clicked.connect(self._on_save_clicked)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_delete.clicked.connect(self._on_delete_clicked)
        self.btn_add_ingredient.clicked.connect(
            self._on_add_ingredient_clicked
        )
        self.btn_remove_ingredient.clicked.connect(
            self._on_remove_ingredient_clicked
        )
        self.btn_add_step.clicked.connect(self._on_add_step_clicked)
        self.btn_choose_cover.clicked.connect(self._on_choose_cover)

        self._populate_categories()
        self._configure_mode()

    # ---------- режим ----------

    def _configure_mode(self) -> None:
        if self._recipe_id is None:
            self.setWindowTitle("Добавить рецепт")
            self.btn_delete.setVisible(False)
        else:
            self.setWindowTitle("Редактировать рецепт")
            self.btn_delete.setVisible(True)
            self._load_recipe()

    # ---------- категории ----------

    def _populate_categories(self) -> None:
        self.combo_category.clear()
        for row in self._db.get_categories():
            self.combo_category.addItem(row["name"], row["id"])

    # ---------- загрузка рецепта ----------

    def _load_recipe(self) -> None:
        row = self._db.get_recipe(self._recipe_id)
        if row is None:
            QMessageBox.warning(self, "Ошибка", "Рецепт не найден.")
            self.reject()
            return

        self.edit_title.setText(row["title"])
        self.edit_description.setPlainText(row["description"] or "")

        try:
            servings_val = (
                int(row["servings"]) if row["servings"] is not None else 1
            )
        except (TypeError, ValueError):
            servings_val = 1
        self.spin_servings.setValue(servings_val)

        self.spin_preparation_time.setValue(row["preparation_time"] or 0)
        self.spin_cooking_time.setValue(row["cooking_time"] or 0)

        cat_id = row["category_id"]
        if cat_id is not None:
            idx = self.combo_category.findData(cat_id)
            if idx >= 0:
                self.combo_category.setCurrentIndex(idx)

        diff = row["difficulty"]
        if diff:
            i = self.combo_difficulty.findText(diff)
            if i >= 0:
                self.combo_difficulty.setCurrentIndex(i)

        # обложка: в БД хранится относительный путь (resources/...), превращаем в абсолютный
        self._cover_photo_path = row["cover_photo_path"]
        abs_cover = norm_path(self._cover_photo_path)
        if abs_cover:
            pix = QPixmap(abs_cover)
            if not pix.isNull():
                self.label_cover_preview.setPixmap(
                    pix.scaledToWidth(
                        120, Qt.TransformationMode.SmoothTransformation
                    )
                )
        else:
            self.label_cover_preview.setText("Нет фото")
            self.label_cover_preview.setPixmap(QPixmap())

        self._load_ingredients_from_db()
        self._load_steps_from_db()

    # ---------- загрузка ингредиентов ----------

    def _load_ingredients_from_db(self) -> None:
        self.table_ingredients.setRowCount(0)
        ingredients = self._db.get_ingredients_for_recipe(self._recipe_id)
        for ing in ingredients:
            row_idx = self.table_ingredients.rowCount()
            self.table_ingredients.insertRow(row_idx)

            name_item = QTableWidgetItem(ing["name"] or "")
            amount = ing["amount"]
            unit = ing["unit"] or ""

            if amount is not None and amount != 0:
                qty_text = f"{amount:g} {unit}".strip()
            else:
                qty_text = unit

            self.table_ingredients.setItem(row_idx, 0, name_item)
            self.table_ingredients.setItem(
                row_idx, 1, QTableWidgetItem(qty_text)
            )

    # ---------- загрузка шагов ----------

    def _load_steps_from_db(self) -> None:
        self._steps.clear()
        layout = self.verticalLayout_steps_container
        while layout.count() > 0:
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        steps = self._db.get_steps_for_recipe(self._recipe_id)
        for idx, step in enumerate(steps, start=1):
            photo_rel = step["photo_path"]
            abs_photo = norm_path(photo_rel)
            text = step["text"]
            self._steps.append((photo_rel, text))
            self._add_step_widget(idx, text, abs_photo)

    # ---------- обложка ----------

    def _on_choose_cover(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите обложку рецепта",
            "",
            "Изображения (*.png *.jpg *.jpeg *.bmp)",
        )
        if not path:
            return

        rel_path = make_relative_image(path)
        self._cover_photo_path = rel_path

        abs_path = norm_path(rel_path)
        if abs_path:
            pix = QPixmap(abs_path)
            if not pix.isNull():
                self.label_cover_preview.setPixmap(
                    pix.scaledToWidth(
                        120, Qt.TransformationMode.SmoothTransformation
                    )
                )

    # ---------- ингредиенты UI ----------

    def _on_add_ingredient_clicked(self) -> None:
        self.table_ingredients.insertRow(self.table_ingredients.rowCount())

    def _on_remove_ingredient_clicked(self) -> None:
        row = self.table_ingredients.currentRow()
        if row >= 0:
            self.table_ingredients.removeRow(row)

    # ---------- шаги UI ----------

    def _add_step_widget(
        self,
        step_no: int,
        text: str,
        photo_path_abs: Optional[str],
    ) -> None:
        layout = self.verticalLayout_steps_container
        root = ClickableStepWidget(self)
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 8, 8)
        v.setSpacing(4)

        def make_mouse_handler(widget: QLabel):
            def handler(event):
                if event.button() == Qt.MouseButton.LeftButton:
                    for i in range(layout.count()):
                        if layout.itemAt(i).widget() is root:
                            self.on_step_clicked(i)
                            break
                else:
                    QLabel.mousePressEvent(widget, event)

            return handler

        lbl_title = QLabel(f"Шаг {step_no}")
        lbl_title.setStyleSheet("font-weight: bold;")
        lbl_title.mousePressEvent = make_mouse_handler(lbl_title)
        v.addWidget(lbl_title)

        if text:
            lbl_text = QLabel(text)
            lbl_text.setWordWrap(True)
            lbl_text.mousePressEvent = make_mouse_handler(lbl_text)
            v.addWidget(lbl_text)

        if photo_path_abs:
            lbl_img = QLabel()
            lbl_img.setMinimumHeight(80)
            lbl_img.setAlignment(Qt.AlignmentFlag.AlignLeft)
            pix = QPixmap(photo_path_abs)
            if not pix.isNull():
                lbl_img.setPixmap(
                    pix.scaledToWidth(
                        140, Qt.TransformationMode.SmoothTransformation
                    )
                )
            lbl_img.mousePressEvent = make_mouse_handler(lbl_img)
            v.addWidget(lbl_img)

        layout.addWidget(root)

    def _on_add_step_clicked(self) -> None:
        dlg = StepEditorDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        photo_path_raw, text = dlg.get_data()
        rel_path = make_relative_image(photo_path_raw) if photo_path_raw else None
        abs_path = norm_path(rel_path) if rel_path else None

        self._steps.append((rel_path, text))
        step_no = len(self._steps)
        self._add_step_widget(step_no, text, abs_path)

    # ---------- клик по шагу ----------

    def on_step_clicked(self, step_index: int) -> None:
        """Открыть меню для шага по его индексу в layout."""
        layout = self.verticalLayout_steps_container
        if step_index < 0 or step_index >= layout.count():
            return

        self._current_step_index = step_index

        menu = QMenu(self)
        act_edit = menu.addAction("Редактировать")
        act_delete = menu.addAction("Удалить")
        act_cancel = menu.addAction("Отмена")

        action = menu.exec(self.mapToGlobal(self.cursor().pos()))
        if action is None or action is act_cancel:
            return

        idx = self._current_step_index
        if action is act_delete:
            self._delete_step(idx)
        elif action is act_edit:
            self._edit_step(idx)

    def _delete_step(self, idx: int) -> None:
        """Удалить шаг с данным индексом и перенумеровать остальные."""
        if idx < 0 or idx >= len(self._steps):
            return

        self._steps.pop(idx)

        layout = self.verticalLayout_steps_container
        item = layout.takeAt(idx)
        if item is not None and item.widget() is not None:
            w = item.widget()
            w.setParent(None)
            w.deleteLater()

        # обновляем подписи "Шаг N"
        for i in range(layout.count()):
            w = layout.itemAt(i).widget()
            if w is None:
                continue
            lbl_title = w.findChild(QLabel)
            if lbl_title is not None:
                lbl_title.setText(f"Шаг {i + 1}")

    def _edit_step(self, idx: int) -> None:
        """Отредактировать шаг с данным индексом и перерисовать виджет."""
        if idx < 0 or idx >= len(self._steps):
            return

        cur_photo_rel, cur_text = self._steps[idx]
        cur_photo_abs = norm_path(cur_photo_rel)

        dlg = StepEditorDialog(self)
        if cur_photo_abs:
            dlg._photo_path = cur_photo_abs
            pix = QPixmap(cur_photo_abs)
            if not pix.isNull():
                dlg.label_image.setPixmap(
                    pix.scaledToWidth(
                        500, Qt.TransformationMode.SmoothTransformation
                    )
                )
        dlg.edit_text.setPlainText(cur_text or "")

        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        new_photo_raw, new_text = dlg.get_data()
        new_rel = make_relative_image(new_photo_raw) if new_photo_raw else None
        new_abs = norm_path(new_rel) if new_rel else None

        self._steps[idx] = (new_rel, new_text)

        layout = self.verticalLayout_steps_container
        w = layout.itemAt(idx).widget()
        if not isinstance(w, QWidget):
            return
        v = w.layout()

        def make_mouse_handler(widget: QLabel):
            def handler(event):
                if event.button() == Qt.MouseButton.LeftButton:
                    for i in range(layout.count()):
                        if layout.itemAt(i).widget() is w:
                            self.on_step_clicked(i)
                            break
                else:
                    QLabel.mousePressEvent(widget, event)

            return handler

        # очищаем старое содержимое
        for i in reversed(range(v.count())):
            item = v.takeAt(i)
            if item.widget():
                item.widget().deleteLater()

        # пересоздаем заголовок, текст и картинку
        lbl_title = QLabel(f"Шаг {idx + 1}")
        lbl_title.setStyleSheet("font-weight: bold;")
        lbl_title.mousePressEvent = make_mouse_handler(lbl_title)
        v.addWidget(lbl_title)

        if new_text:
            lbl_text = QLabel(new_text)
            lbl_text.setWordWrap(True)
            lbl_text.mousePressEvent = make_mouse_handler(lbl_text)
            v.addWidget(lbl_text)

        if new_abs:
            lbl_img = QLabel()
            lbl_img.setMinimumHeight(80)
            lbl_img.setAlignment(Qt.AlignmentFlag.AlignLeft)
            pix = QPixmap(new_abs)
            if not pix.isNull():
                lbl_img.setPixmap(
                    pix.scaledToWidth(
                        140, Qt.TransformationMode.SmoothTransformation
                    )
                )
            lbl_img.mousePressEvent = make_mouse_handler(lbl_img)
            v.addWidget(lbl_img)

    # ---------- сохранение ингредиентов / шагов ----------

    def _save_ingredients_to_db(self) -> None:
        if self._recipe_id is None:
            return

        existing = self._db.get_ingredients_for_recipe(self._recipe_id)
        for row in existing:
            self._db.delete_ingredient(row["id"])

        rows = self.table_ingredients.rowCount()
        current_serves = self.spin_servings.value() or 1

        for r in range(rows):
            name_item = self.table_ingredients.item(r, 0)
            qty_item = self.table_ingredients.item(r, 1)

            name = name_item.text().strip() if name_item else ""
            qty_text = qty_item.text().strip() if qty_item else ""

            if not name and not qty_text:
                continue

            m = re.match(r"\s*([0-9]+(?:[.,][0-9]+)?)\s*(.*)", qty_text)
            if m:
                amount = float(m.group(1).replace(",", "."))
                unit = m.group(2).strip() or ""
            else:
                amount = 0.0
                unit = qty_text

            base_serves = int(current_serves) or 1
            self._db.add_ingredient(
                self._recipe_id, name, amount, unit, base_serves
            )

    def _save_steps_to_db(self) -> None:
        if self._recipe_id is None:
            return

        self._db.delete_steps_for_recipe(self._recipe_id)
        for idx, (photo_rel, text) in enumerate(self._steps, start=1):
            self._db.add_step(self._recipe_id, idx, text, photo_rel)

    # ---------- сохранение рецепта ----------

    def _on_save_clicked(self) -> None:
        title = self.edit_title.text().strip()
        if not title:
            QMessageBox.warning(self, "Ошибка", "Введите название рецепта.")
            self.edit_title.setFocus()
            return

        category_id = self.combo_category.currentData()
        servings = int(self.spin_servings.value())
        description = self.edit_description.toPlainText().strip()
        difficulty = (
            self.combo_difficulty.currentText().strip() or "Легкий"
        )
        prep_time = int(self.spin_preparation_time.value()) or None
        cook_time = int(self.spin_cooking_time.value()) or None

        ingredients_lines: list[str] = []
        rows = self.table_ingredients.rowCount()
        for r in range(rows):
            name_item = self.table_ingredients.item(r, 0)
            qty_item = self.table_ingredients.item(r, 1)
            if not name_item and not qty_item:
                continue
            name = name_item.text().strip() if name_item else ""
            qty = qty_item.text().strip() if qty_item else ""
            if name or qty:
                ingredients_lines.append(f"{name} — {qty}")
        ingredients_text = "\n".join(ingredients_lines)

        texts_only = [t for _p, t in self._steps if t]
        instructions = "\n\n".join(texts_only) if texts_only else ""

        if self._recipe_id is None:
            self._recipe_id = self._db.add_recipe(
                title,
                description,
                ingredients_text,
                prep_time,
                cook_time,
                difficulty,
                servings,
                category_id,
                self._cover_photo_path,
                False,
            )
        else:
            self._db.update_recipe(
                self._recipe_id,
                title,
                description,
                ingredients_text,
                prep_time,
                cook_time,
                difficulty,
                servings,
                category_id,
                self._cover_photo_path,
                False,
            )

        self._save_ingredients_to_db()
        self._save_steps_to_db()
        self.accept()

    # ---------- удаление рецепта ----------

    def _on_delete_clicked(self) -> None:
        if self._recipe_id is None:
            return

        answer = QMessageBox.question(
            self,
            "Удалить рецепт",
            "Вы уверены, что хотите удалить рецепт?",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._db.delete_recipe(self._recipe_id)
            self.accept()

    # ---------- клавиатура ----------

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._on_save_clicked()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)
