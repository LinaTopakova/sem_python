from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable, Optional
import sys

def get_writable_db_path() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent  # рядом с exe
    else:
        base = Path(__file__).resolve().parent        # рядом с исходниками

    db_path = base / "recipes.db"

    if not db_path.exists():
        # берём шаблон из ./resources/recipes_template.db
        if getattr(sys, "frozen", False):
            resources_base = Path(sys._MEIPASS)       # в exe: корень ресурсов
        else:
            resources_base = Path(__file__).resolve().parent  # папка с db.py

        template = resources_base / "resources" / "recipes_template.db"
        db_path.write_bytes(template.read_bytes())

    return db_path


DB_PATH = get_writable_db_path()


DB_PATH = get_writable_db_path()



class RecipeDatabase:
    def __init__(self, path: Path | str = DB_PATH):
        self.path = Path(path)
        self.connection = sqlite3.connect(self.path)
        self.connection.row_factory = sqlite3.Row

    # ---------- служебные методы ----------

    def close(self) -> None:
        if self.connection:
            self.connection.close()
            self.connection = None

    def _execute(
        self,
        sql: str,
        params: Iterable | None = None,
        fetch: Optional[str] = None,
    ):
        cur = self.connection.cursor()
        cur.execute(sql, tuple(params or []))
        if fetch == "one":
            return cur.fetchone()
        if fetch == "all":
            return cur.fetchall()
        return cur

    # ---------- категории ----------

    def get_categories(self) -> list[sqlite3.Row]:
        sql = "SELECT id, name, description, icon_name FROM categories ORDER BY id"
        return list(self._execute(sql, fetch="all"))

    # ---------- рецепты ----------

    def get_all_recipes(self) -> list[sqlite3.Row]:
        sql = """
        SELECT r.*, c.name AS category_name
        FROM recipes AS r
        LEFT JOIN categories AS c ON c.id = r.category_id
        ORDER BY r.created_date DESC, r.id DESC
        """
        return list(self._execute(sql, fetch="all"))

    def get_recipes_by_category(self, category_id: int | None) -> list[sqlite3.Row]:
        if category_id is None:
            return self.get_all_recipes()
        sql = """
        SELECT r.*, c.name AS category_name
        FROM recipes AS r
        LEFT JOIN categories AS c ON c.id = r.category_id
        WHERE r.category_id = ?
        ORDER BY r.created_date DESC, r.id DESC
        """
        return list(self._execute(sql, (category_id,), fetch="all"))

    def search_recipes(self, text: str) -> list[sqlite3.Row]:
        pattern = f"%{text.lower()}%"
        sql = """
        SELECT r.*, c.name AS category_name
        FROM recipes AS r
        LEFT JOIN categories AS c ON c.id = r.category_id
        WHERE lower(r.title) LIKE ?
           OR lower(r.description) LIKE ?
           OR lower(r.ingredients) LIKE ?
        ORDER BY r.title
        """
        return list(self._execute(sql, (pattern, pattern, pattern), fetch="all"))

    def get_recipe(self, recipe_id: int) -> Optional[sqlite3.Row]:
        sql = "SELECT * FROM recipes WHERE id = ?"
        return self._execute(sql, (recipe_id,), fetch="one")

    def add_recipe(
        self,
        title: str,
        description: str,
        ingredients: str,
        preparation_time: Optional[int],
        cooking_time: Optional[int],
        difficulty: str,
        servings: Optional[int],
        category_id: Optional[int],
        cover_photo_path: Optional[str],
        is_favorite: bool = False,
    ) -> int:
        sql = """
        INSERT INTO recipes (
            title, description, ingredients,
            preparation_time, cooking_time, total_time,
            difficulty, servings, category_id,
            cover_photo_path, is_favorite
        )
        VALUES (
            ?, ?, ?,
            ?, ?, COALESCE(?, 0) + COALESCE(?, 0),
            ?, ?, ?,
            ?, ?
        )
        """
        cur = self._execute(
            sql,
            (
                title,
                description,
                ingredients,
                preparation_time,
                cooking_time,
                preparation_time,
                cooking_time,
                difficulty,
                servings,
                category_id,
                cover_photo_path,
                int(is_favorite),
            ),
        )
        self.connection.commit()
        return int(cur.lastrowid)

    def update_recipe(
        self,
        recipe_id: int,
        title: str,
        description: str,
        ingredients: str,
        preparation_time: Optional[int],
        cooking_time: Optional[int],
        difficulty: str,
        servings: Optional[int],
        category_id: Optional[int],
        cover_photo_path: Optional[str],
        is_favorite: bool,
    ) -> None:
        sql = """
        UPDATE recipes
        SET title = ?,
            description = ?,
            ingredients = ?,
            preparation_time = ?,
            cooking_time = ?,
            total_time = COALESCE(?, 0) + COALESCE(?, 0),
            difficulty = ?,
            servings = ?,
            category_id = ?,
            cover_photo_path = ?,
            is_favorite = ?,
            modified_date = CURRENT_TIMESTAMP
        WHERE id = ?
        """
        self._execute(
            sql,
            (
                title,
                description,
                ingredients,
                preparation_time,
                cooking_time,
                preparation_time,
                cooking_time,
                difficulty,
                servings,
                category_id,
                cover_photo_path,
                int(is_favorite),
                recipe_id,
            ),
        )
        self.connection.commit()

    def delete_recipe(self, recipe_id: int) -> None:
        sql = "DELETE FROM recipes WHERE id = ?"
        self._execute(sql, (recipe_id,))
        self.connection.commit()

    # ---------- избранное ----------

    def set_favorite(self, recipe_id: int, is_favorite: bool) -> None:
        sql = "UPDATE recipes SET is_favorite = ? WHERE id = ?"
        self._execute(sql, (int(is_favorite), recipe_id))
        self.connection.commit()

    def get_favorite_recipes(self) -> list[sqlite3.Row]:
        sql = """
        SELECT r.*, c.name AS category_name
        FROM recipes AS r
        LEFT JOIN categories AS c ON c.id = r.category_id
        WHERE r.is_favorite = 1
        ORDER BY r.title
        """
        return list(self._execute(sql, fetch="all"))

    def toggle_favorite(self, recipe_id: int, is_favorite: bool) -> None:
        sql = "UPDATE recipes SET is_favorite = ? WHERE id = ?"
        self._execute(sql, (int(is_favorite), recipe_id))
        self.connection.commit()

    # ---------- ингредиенты с количествами ----------

    def get_ingredients_for_recipe(self, recipe_id: int) -> list[sqlite3.Row]:
        sql = """
        SELECT id, recipe_id, name, amount, unit, base_serves
        FROM recipe_ingredients
        WHERE recipe_id = ?
        ORDER BY id
        """
        return list(self._execute(sql, (recipe_id,), fetch="all"))

    def add_ingredient(
        self,
        recipe_id: int,
        name: str,
        amount: float,
        unit: str,
        base_serves: int,
    ) -> int:
        sql = """
        INSERT INTO recipe_ingredients (recipe_id, name, amount, unit, base_serves)
        VALUES (?, ?, ?, ?, ?)
        """
        cur = self._execute(sql, (recipe_id, name, amount, unit, base_serves))
        self.connection.commit()
        return int(cur.lastrowid)

    def update_ingredient(
        self,
        ingredient_id: int,
        name: str,
        amount: float,
        unit: str,
        base_serves: int,
    ) -> None:
        sql = """
        UPDATE recipe_ingredients
        SET name = ?, amount = ?, unit = ?, base_serves = ?
        WHERE id = ?
        """
        self._execute(sql, (name, amount, unit, base_serves, ingredient_id))
        self.connection.commit()

    def delete_ingredient(self, ingredient_id: int) -> None:
        sql = "DELETE FROM recipe_ingredients WHERE id = ?"
        self._execute(sql, (ingredient_id,))
        self.connection.commit()

    # ---------- шаги рецепта ----------

    def get_steps_for_recipe(self, recipe_id: int) -> list[sqlite3.Row]:
        sql = """
        SELECT id, recipe_id, step_no, text, photo_path
        FROM recipe_steps
        WHERE recipe_id = ?
        ORDER BY step_no
        """
        return list(self._execute(sql, (recipe_id,), fetch="all"))

    def delete_steps_for_recipe(self, recipe_id: int) -> None:
        sql = "DELETE FROM recipe_steps WHERE recipe_id = ?"
        self._execute(sql, (recipe_id,))
        self.connection.commit()

    def add_step(
        self,
        recipe_id: int,
        step_no: int,
        text: str,
        photo_path: Optional[str],
    ) -> int:
        sql = """
        INSERT INTO recipe_steps (recipe_id, step_no, text, photo_path)
        VALUES (?, ?, ?, ?)
        """
        cur = self._execute(sql, (recipe_id, step_no, text, photo_path))
        self.connection.commit()
        return int(cur.lastrowid)

    # ---------- план недели ----------

    def get_week_plan_for_day(self, day: str) -> list[sqlite3.Row]:
        sql = """
        SELECT wp.id,
               wp.recipe_id,
               wp.planned_time,
               wp.planned_clock,
               r.title
        FROM week_plan AS wp
        JOIN recipes AS r ON r.id = wp.recipe_id
        WHERE wp.day_of_week = ?
        ORDER BY
            CASE WHEN wp.planned_clock IS NULL OR wp.planned_clock = '' THEN 1 ELSE 0 END,
            substr(wp.planned_clock, 1, 2),
            substr(wp.planned_clock, 4, 2),
            wp.id
        """
        return list(self._execute(sql, (day,), fetch="all"))

    def add_week_plan_item(
        self,
        day: str,
        recipe_id: int,
        planned_time: Optional[int] = None,
        planned_clock: Optional[str] = None,
    ) -> int:
        sql = """
        INSERT INTO week_plan (day_of_week, recipe_id, planned_time, planned_clock)
        VALUES (?, ?, ?, ?)
        """
        cur = self._execute(sql, (day, recipe_id, planned_time, planned_clock))
        self.connection.commit()
        return int(cur.lastrowid)

    def delete_week_plan_item(self, item_id: int) -> None:
        sql = "DELETE FROM week_plan WHERE id = ?"
        self._execute(sql, (item_id,))
        self.connection.commit()

    def clear_week_plan_for_day(self, day: str) -> None:
        sql = "DELETE FROM week_plan WHERE day_of_week = ?"
        self._execute(sql, (day,))
        self.connection.commit()

    def get_full_week_plan(self) -> list[sqlite3.Row]:
        sql = """
        SELECT wp.id,
               wp.day_of_week,
               wp.recipe_id,
               wp.planned_time,
               wp.planned_clock,
               r.title
        FROM week_plan AS wp
        JOIN recipes AS r ON r.id = wp.recipe_id
        ORDER BY
            CASE wp.day_of_week
                WHEN 'mon' THEN 1
                WHEN 'tue' THEN 2
                WHEN 'wed' THEN 3
                WHEN 'thu' THEN 4
                WHEN 'fri' THEN 5
                WHEN 'sat' THEN 6
                WHEN 'sun' THEN 7
            END,
            wp.id
        """
        return list(self._execute(sql, fetch="all"))

    # ---------- фильтрация и сортировка в памяти ----------

    def filter_and_sort_recipes(
        self,
        recipes: list[sqlite3.Row],
        time_filter_index: int,
        difficulty_text: str,
        only_favorites: bool,
        sort_mode_index: int,
    ) -> list[sqlite3.Row]:
        """Применяет фильтры времени, сложности, избранного и сортировку."""
        result = list(recipes)

        # фильтр по времени (total_time в минутах)
        def time_ok(row: sqlite3.Row) -> bool:
            t = row["total_time"]
            if t is None:
                return True
            if time_filter_index == 1:  # До 30 мин
                return t <= 30
            if time_filter_index == 2:  # До 60 мин
                return t <= 60
            if time_filter_index == 3:  # Более 60 мин
                return t > 60
            return True  # "Все"

        # фильтр по сложности
        def diff_ok(row: sqlite3.Row) -> bool:
            if difficulty_text == "Все":
                return True
            return row["difficulty"] == difficulty_text

        # фильтр по избранному
        def fav_ok(row: sqlite3.Row) -> bool:
            if not only_favorites:
                return True
            return bool(row["is_favorite"])

        result = [
            r
            for r in result
            if time_ok(r) and diff_ok(r) and fav_ok(r)
        ]

        # сортировка
        if sort_mode_index == 0:  # По дате
            result.sort(
                key=lambda r: (r["created_date"], r["id"]),
                reverse=True,
            )
        elif sort_mode_index == 1:  # Время
            result.sort(
                key=lambda r: (r["total_time"] is None, r["total_time"] or 0)
            )
        elif sort_mode_index == 2:  # Сложность
            order = {"Легкий": 0, "Средний": 1, "Сложный": 2}
            result.sort(key=lambda r: order.get(r["difficulty"], 99))

        return result
