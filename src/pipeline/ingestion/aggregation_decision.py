
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

@dataclass
class GroupDecision:
    group_name: str
    action: str                   # "aggregate" | "keep"
    columns: list[str]
    reason: str
    metrics: dict = field(default_factory=dict)


@dataclass
class AggregationDecision:
    decisions: dict[str, GroupDecision]
    global_warnings: list[str] = field(default_factory=list)
    
    def to_log(self) -> list[dict]:
        return [
            {
                "group": d.group_name,
                "action": d.action,
                "columns": d.columns,
                "reason": d.reason,
                "metrics": d.metrics,
            }
            for d in self.decisions.values()
        ]


# ============================================================
# Decision engine
# ============================================================

class AggregationDecider:
    """
    Quyết định gộp cột dựa trên chính sách.
    
    Thứ tự ưu tiên:
    1. User preference (nếu user chỉ định "keep" hoặc "aggregate")
    2. group default_action (từ template)
    3. Policy method (auto / aggregate_all / keep_all)
    4. Phân tích dữ liệu (correlation, VIF, số dòng)
    """
    
    def __init__(self, policy: dict):
        self.policy = policy
    
    def decide(
        self,
        df: pd.DataFrame,
        candidate_groups: dict,
    ) -> AggregationDecision:
        """
        Quyết định gộp cho tất cả nhóm.
        
        Args:
            df: DataFrame đã map cột.
            candidate_groups: Dict {group_name: {columns, default_action}}.
        
        Returns:
            AggregationDecision.
        """
        decisions = {}
        warnings = []
        
        for group_name, group_info in candidate_groups.items():
            # Lọc cột thực sự có trong df
            available_cols = [
                c for c in group_info.get("columns", [])
                if c in df.columns
            ]
            
            if not available_cols:
                warnings.append(
                    f"Nhóm '{group_name}': không có cột nào trong dữ liệu."
                )
                continue
            
            decision = self._decide_group(
                df=df,
                group_name=group_name,
                columns=available_cols,
                default_action=group_info.get("default_action", "auto"),
            )
            decisions[group_name] = decision
        
        return AggregationDecision(decisions=decisions, global_warnings=warnings)
    
    # --------------------------------------------------------
    # Quyết định cho một nhóm
    # --------------------------------------------------------
    
    def _decide_group(
        self,
        df: pd.DataFrame,
        group_name: str,
        columns: list[str],
        default_action: str,
    ) -> GroupDecision:
        """Quyết định cho một nhóm cụ thể."""
        
        # ===== Trường hợp 1: Chỉ có 1 cột =====
        if len(columns) <= 1:
            return GroupDecision(
                group_name=group_name,
                action="keep",
                columns=columns,
                reason="Chỉ có 1 cột, không cần gộp.",
                metrics={"n_columns": len(columns)},
            )
        
        # ===== Trường hợp 2: User yêu cầu keep =====
        if self.policy["user_preference"] == "keep":
            return GroupDecision(
                group_name=group_name,
                action="keep",
                columns=columns,
                reason="User yêu cầu giữ riêng.",
                metrics={"n_columns": len(columns)},
            )
        
        # ===== Trường hợp 3: User yêu cầu aggregate =====
        if self.policy["user_preference"] == "aggregate":
            return GroupDecision(
                group_name=group_name,
                action="aggregate",
                columns=columns,
                reason="User yêu cầu gộp.",
                metrics={"n_columns": len(columns)},
            )
        
        # ===== Trường hợp 4: Method cố định =====
        if self.policy["method"] == "keep_all":
            return GroupDecision(
                group_name=group_name,
                action="keep",
                columns=columns,
                reason="Policy: keep_all.",
                metrics={"n_columns": len(columns)},
            )
        
        if self.policy["method"] == "aggregate_all":
            return GroupDecision(
                group_name=group_name,
                action="aggregate",
                columns=columns,
                reason="Policy: aggregate_all.",
                metrics={"n_columns": len(columns)},
            )
        
        # ===== Trường hợp 5: Auto — phân tích dữ liệu =====
        return self._analyze_and_decide(df, group_name, columns)
    
    # --------------------------------------------------------
    # Phân tích dữ liệu để quyết định
    # --------------------------------------------------------
    
    def _analyze_and_decide(
        self,
        df: pd.DataFrame,
        group_name: str,
        columns: list[str],
    ) -> GroupDecision:
        """Phân tích correlation, VIF, số dòng để quyết định."""
        
        metrics = {}
        
        # --- Kiểm tra số dòng ---
        n_rows = len(df)
        min_required = self.policy["min_data_points_per_column"] * len(columns)
        
        metrics["n_rows"] = n_rows
        metrics["n_columns"] = len(columns)
        metrics["min_rows_required"] = min_required
        
        if n_rows < min_required:
            return GroupDecision(
                group_name=group_name,
                action="aggregate",
                columns=columns,
                reason=(
                    f"Chỉ có {n_rows} dòng, không đủ để ước lượng "
                    f"{len(columns)} cột (cần ≥ {min_required})."
                ),
                metrics=metrics,
            )
        
        # --- Loại bỏ dòng có NaN trong các cột này ---
        sub_df = df[columns].dropna()
        
        if len(sub_df) < min_required:
            return GroupDecision(
                group_name=group_name,
                action="aggregate",
                columns=columns,
                reason=(
                    f"Sau khi loại NaN, chỉ còn {len(sub_df)} dòng, "
                    f"không đủ để ước lượng riêng."
                ),
                metrics=metrics,
            )
        
        # --- Tính correlation ---
        corr_matrix = sub_df.corr().abs()
        
        # Lấy correlation lớn nhất (không tính đường chéo)
        mask = np.triu(np.ones(corr_matrix.shape), k=1).astype(bool)
        max_corr = corr_matrix.where(mask).max().max()
        metrics["max_correlation"] = float(max_corr)
        
        # --- Tính VIF ---
        max_vif = self._compute_max_vif(sub_df)
        metrics["max_vif"] = max_vif
        
        # --- Quyết định ---
        if max_corr > self.policy["correlation_threshold"]:
            return GroupDecision(
                group_name=group_name,
                action="aggregate",
                columns=columns,
                reason=(
                    f"Tương quan cao ({max_corr:.2f} > "
                    f"{self.policy['correlation_threshold']})."
                ),
                metrics=metrics,
            )
        
        if max_vif > self.policy["vif_threshold"]:
            return GroupDecision(
                group_name=group_name,
                action="aggregate",
                columns=columns,
                reason=(
                    f"VIF cao ({max_vif:.1f} > "
                    f"{self.policy['vif_threshold']})."
                ),
                metrics=metrics,
            )
        
        # --- Không có vấn đề gì → giữ riêng ---
        return GroupDecision(
            group_name=group_name,
            action="keep",
            columns=columns,
            reason=(
                f"Tương quan thấp ({max_corr:.2f}), "
                f"VIF thấp ({max_vif:.1f})."
            ),
            metrics=metrics,
        )
    
    # --------------------------------------------------------
    # Tính VIF
    # --------------------------------------------------------
    
    def _compute_max_vif(self, df: pd.DataFrame) -> float:
        """
        Tính VIF lớn nhất trong các cột.
        
        VIF_j = 1 / (1 - R²_j)
        trong đó R²_j là R² khi hồi quy cột j lên các cột còn lại.
        
        Dùng numpy để tránh phụ thuộc statsmodels.
        """
        try:
            X = df.values.astype(float)
            n_cols = X.shape[1]
            
            if n_cols < 2:
                return 1.0
            
            vif_values = []
            
            for j in range(n_cols):
                # Hồi quy cột j lên các cột còn lại
                y = X[:, j]
                X_others = np.delete(X, j, axis=1)
                
                # Thêm intercept
                X_others_with_const = np.column_stack([
                    np.ones(X_others.shape[0]),
                    X_others,
                ])
                
                # Least squares
                try:
                    coef, _, _, _ = np.linalg.lstsq(
                        X_others_with_const, y, rcond=None
                    )
                    y_pred = X_others_with_const @ coef
                    
                    # R²
                    ss_res = np.sum((y - y_pred) ** 2)
                    ss_tot = np.sum((y - y.mean()) ** 2)
                    
                    if ss_tot == 0:
                        vif_values.append(1.0)
                        continue
                    
                    r_squared = 1 - (ss_res / ss_tot)
                    
                    # Tránh chia cho 0
                    if r_squared >= 1.0:
                        vif_values.append(float("inf"))
                    else:
                        vif_values.append(1.0 / (1.0 - r_squared))
                
                except np.linalg.LinAlgError:
                    vif_values.append(float("inf"))
            
            return float(max(vif_values))
        
        except Exception:
            return float("inf")