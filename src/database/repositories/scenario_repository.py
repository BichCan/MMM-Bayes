from __future__ import annotations

import json
import logging
from typing import Any

from ..base_repository import BaseRepository

logger = logging.getLogger(__name__)


class ScenarioRepository(BaseRepository):
    table_name = "scenarios"
    primary_key = "scenario_id"

    def create(
        self,
        model_id: int,
        user_id: int,
        name: str,
        budget_config: dict[str, Any],
        description: str | None = None,
        scenario_type: str = "optimized",
        constraints: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> int:
        b_cfg_str = json.dumps(budget_config)
        constr_str = json.dumps(constraints or {})
        sql = """
            INSERT INTO scenarios (
                model_id, user_id, name, description, scenario_type,
                budget_config_json, constraints_json, status,
                created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, 'pending', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            RETURNING scenario_id;
        """
        scenario_id = self.db.execute_write(
            sql,
            (
                model_id,
                user_id,
                name,
                description,
                scenario_type,
                b_cfg_str,
                constr_str,
            ),
        )
        logger.info("Created scenario '%s' (ID: %d)", name, scenario_id)
        return scenario_id

    def update_results(
        self,
        scenario_id: int,
        results: dict[str, Any],
        total_budget: float,
        expected_revenue: float,
        expected_roi: float,
    ) -> bool:
        res_str = json.dumps(results)
        sql = """
            UPDATE scenarios
            SET results_json = %s,
                total_budget = %s,
                expected_revenue = %s,
                expected_roi = %s,
                status = 'ready',
                updated_at = CURRENT_TIMESTAMP
            WHERE scenario_id = %s
        """
        return (
            self.db.execute_write(
                sql,
                (
                    res_str,
                    total_budget,
                    expected_revenue,
                    expected_roi,
                    scenario_id,
                ),
            )
            > 0
        )

    def get_by_model(self, model_id: int) -> list[dict[str, Any]]:
        sql = "SELECT * FROM scenarios WHERE model_id = %s ORDER BY scenario_id DESC"
        rows = self.db.execute(sql, (model_id,))
        return self._rows_to_dicts(rows)

    def get_by_user(self, user_id: int) -> list[dict[str, Any]]:
        sql = "SELECT * FROM scenarios WHERE user_id = %s ORDER BY scenario_id DESC"
        rows = self.db.execute(sql, (user_id,))
        return self._rows_to_dicts(rows)
