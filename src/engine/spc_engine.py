"""
SPC引擎 - EWMA控制图实现
对各医院各环节的历史TAT建立正常波动基线，检测系统性漂移
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Tuple
from datetime import datetime
import math


@dataclass
class EWMAParams:
    """EWMA控制图参数"""
    lambda_: float = 0.3  # 平滑系数
    sigma_multiplier: float = 3.0  # 控制限倍数（3-sigma）
    # UCL/LCL会在计算时动态确定
    target: Optional[float] = None  # 目标值（可选，默认使用均值


@dataclass
class SPCStageResult:
    """单个环节的SPC结果"""
    stage_code: str
    stage_name: str
    hospital_id: str
    # 统计数据
    mean: float
    std: float
    count: int
    # EWMA值
    ewma_value: Optional[float] = None
    # 控制限
    ucl: Optional[float] = None
    lcl: Optional[float] = None
    # 状态
    status: str = "in_control"  # in_control / warning / out_of_control
    # 历史记录（用于后续分析）
    history: List[float] = field(default_factory=list)
    # 漂移检测
    is_drifted: bool = False
    drift_direction: Optional[str] = None  # "up" / "down" / None

    def to_dict(self) -> dict:
        return {
            "stage_code": self.stage_code,
            "stage_name": self.stage_name,
            "hospital_id": self.hospital_id,
            "mean": round(self.mean, 2),
            "std": round(self.std, 2),
            "count": self.count,
            "ewma_value": round(self.ewma_value, 2) if self.ewma_value is not None else None,
            "ucl": round(self.ucl, 2) if self.ucl is not None else None,
            "lcl": round(self.lcl, 2) if self.lcl is not None else None,
            "status": self.status,
            "is_drifted": self.is_drifted,
            "drift_direction": self.drift_direction,
        }


class SPCEngine:
    """SPC引擎 - EWMA控制图"""

    def __init__(self, lambda_: float = 0.3, sigma_multiplier: float = 3.0):
        """
        初始化SPC引擎

        Args:
            lambda_: EWMA平滑系数 (0 < lambda <= 1)，越小越关注历史
            sigma_multiplier: 控制限倍数，默认3-sigma
        """
        self.lambda_ = lambda_
        self.sigma_multiplier = sigma_multiplier
        self.params = EWMAParams(lambda_=lambda_, sigma_multiplier=sigma_multiplier)

    def calculate_ewma(
        self,
        values: List[float],
        target: Optional[float] = None
    ) -> Tuple[float, float, float, float]:
        """
        计算EWMA控制图参数

        Args:
            values: 历史TAT值列表（按时间顺序）
            target: 目标值（可选，默认使用均值）

        Returns:
            (ewma_value, mean, std, ucl, lcl) - EWMA值、均值、标准差、控制上限、控制下限
        """
        if not values:
            return 0.0, 0.0, 0.0, 0.0, 0.0

        n = len(values)
        mean = sum(values) / n

        # 计算标准差
        if n > 1:
            variance = sum((x - mean) ** 2 for x in values) / (n - 1)
            std = math.sqrt(variance)
        else:
            std = 0.0

        # 确定目标值
        if target is None:
            target = mean

        # 计算EWMA值（递归公式：EWMA_t = lambda * x_t + (1-lambda) * EWMA_{t-1}）
        ewma_value = target  # 初始值用target
        for x in values:
            ewma_value = self.lambda_ * x + (1 - self.lambda_) * ewma_value

        # 计算控制限
        # EWMA控制限公式: UCL = target + k * sigma * sqrt(lambda / (2 - lambda))
        # 其中k = sigma_multiplier (通常3)
        if std > 0:
            k = self.sigma_multiplier
            sqrt_factor = math.sqrt(self.lambda_ / (2 - self.lambda_))
            control_limit_range = k * std * sqrt_factor
            ucl = target + control_limit_range
            lcl = target - control_limit_range
        else:
            ucl = target
            lcl = target

        return ewma_value, mean, std, ucl, lcl

    def evaluate_spc_status(
        self,
        ewma_value: float,
        ucl: float,
        lcl: float,
        mean: float,
    ) -> str:
        """
        评估SPC状态

        Args:
            ewma_value: 当前EWMA值
            ucl: 控制上限
            lcl: 控制下限
            mean: 均值（目标）

        Returns:
            状态字符串: in_control / warning / out_of_control
        """
        # 检查是否超出控制限
        if ewma_value > ucl or ewma_value < lcl:
            return "out_of_control"

        # 检查是否在漂移中（EWMA值连续偏离均值）
        # 使用1-sigma作为警告区
        warning_zone = (ucl - mean) / 3  # 约1-sigma位置

        if ewma_value > mean + warning_zone or ewma_value < mean - warning_zone:
            return "warning"

        return "in_control"

    def detect_drift(
        self,
        ewma_history: List[float],
        window_size: int = 5
    ) -> Tuple[bool, Optional[str]]:
        """
        检测系统性漂移

        Args:
            ewma_history: EWMA历史值序列
            window_size: 用于检测漂移的窗口大小

        Returns:
            (is_drifted, direction) - 是否漂移、漂移方向
        """
        if len(ewma_history) < window_size:
            return False, None

        # 比较最近window_size个值与之前window_size个值的均值
        recent = ewma_history[-window_size:]
        previous = ewma_history[-2*window_size:-window_size]

        if not previous:
            return False, None

        recent_mean = sum(recent) / len(recent)
        previous_mean = sum(previous) / len(previous)

        # 如果近期均值显著高于之前（>1-sigma），认为是上升漂移
        if len(recent) > 1:
            recent_std = math.sqrt(sum((x - recent_mean) ** 2 for x in recent) / (len(recent) - 1)) if len(recent) > 1 else 0
        else:
            recent_std = 0

        threshold = recent_std if recent_std > 0 else (sum(recent) / len(recent)) * 0.1

        if recent_mean - previous_mean > threshold:
            return True, "up"
        elif previous_mean - recent_mean > threshold:
            return True, "down"

        return False, None

    def calculate_stage_spc(
        self,
        stage_code: str,
        stage_name: str,
        hospital_id: str,
        tat_values: List[float],
        target: Optional[float] = None,
    ) -> SPCStageResult:
        """
        计算单个环节的SPC状态

        Args:
            stage_code: 环节代码
            stage_name: 环节名称
            hospital_id: 医院ID
            tat_values: 该环节的历史TAT值列表（按时间顺序）
            target: 目标值（可选）

        Returns:
            SPCStageResult: SPC结果
        """
        result = SPCStageResult(
            stage_code=stage_code,
            stage_name=stage_name,
            hospital_id=hospital_id,
            mean=0.0,
            std=0.0,
            count=len(tat_values),
            history=tat_values,
        )

        if not tat_values:
            result.status = "in_control"  # 无数据视为正常
            return result

        # 计算EWMA和控制限
        ewma_value, mean, std, ucl, lcl = self.calculate_ewma(tat_values, target)

        result.ewma_value = ewma_value
        result.mean = mean
        result.std = std
        result.ucl = ucl
        result.lcl = lcl

        # 评估状态
        result.status = self.evaluate_spc_status(ewma_value, ucl, lcl, mean)

        # 检测漂移
        is_drifted, drift_direction = self.detect_drift(tat_values)
        result.is_drifted = is_drifted
        result.drift_direction = drift_direction

        # 如果漂移且漂移导致超限，更新状态
        if is_drifted and result.status == "in_control":
            # 漂移但未超限，标记为warning
            result.status = "warning"

        return result

    def calculate_batch_spc(
        self,
        stage_data: Dict[str, List[float]],
        hospital_id: str,
        stage_names: Dict[str, str],
    ) -> List[SPCStageResult]:
        """
        批量计算多个环节的SPC状态

        Args:
            stage_data: {stage_code: [tat_values]} - 各环节的TAT值
            hospital_id: 医院ID
            stage_names: {stage_code: stage_name} - 环节名称映射

        Returns:
            List[SPCStageResult]: SPC结果列表
        """
        results = []

        for stage_code, tat_values in stage_data.items():
            stage_name = stage_names.get(stage_code, stage_code)
            result = self.calculate_stage_spc(
                stage_code=stage_code,
                stage_name=stage_name,
                hospital_id=hospital_id,
                tat_values=tat_values,
            )
            results.append(result)

        return results


def calculate_historical_stats(values: List[float]) -> Dict[str, float]:
    """
    计算历史数据的统计值

    Args:
        values: 数值列表

    Returns:
        dict: {mean, std, min, max, median, p95}
    """
    if not values:
        return {"mean": 0, "std": 0, "min": 0, "max": 0, "median": 0, "p95": 0}

    n = len(values)
    mean = sum(values) / n
    sorted_vals = sorted(values)

    if n > 1:
        std = math.sqrt(sum((x - mean) ** 2 for x in values) / (n - 1))
    else:
        std = 0

    median = sorted_vals[n // 2]
    p95_idx = int(n * 0.95)
    p95 = sorted_vals[min(p95_idx, n - 1)]

    return {
        "mean": round(mean, 2),
        "std": round(std, 2),
        "min": round(min(values), 2),
        "max": round(max(values), 2),
        "median": round(median, 2),
        "p95": round(p95, 2),
    }