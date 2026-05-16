"""
TAT阈值配置
定义正常/警告/超时常量，支持按医院/科室覆盖默认阈值
"""

from enum import Enum
from typing import Dict, Optional


class ThresholdLevel(Enum):
    """阈值级别"""
    NORMAL = 'normal'      # 正常
    WARNING = 'warning'    # 警告
    OVERDUE = 'overdue'   # 超时


# 阈值级别定义（小时）
# 实际判断时：0 < warning_threshold < overdue_threshold
THRESHOLD_CONFIG = {
    # 默认阈值配置（小时）
    'default': {
        ThresholdLevel.WARNING: 1.5,   # 超过默认阈值的1.5倍开始警告
        ThresholdLevel.OVERDUE: 2.0,   # 超过默认阈值的2倍视为超时
    },
    # 各环节的绝对阈值（小时）
    # 如果设置，则覆盖比例计算
    'absolute': {
        'sampling': {'warning': 6.0, 'overdue': 8.0},
        'fixation': {'warning': 9.0, 'overdue': 12.0},
        'dehydration': {'warning': 12.0, 'overdue': 16.0},
        'embedding': {'warning': 6.0, 'overdue': 8.0},
        'sectioning': {'warning': 6.0, 'overdue': 8.0},
        'staining': {'warning': 9.0, 'overdue': 12.0},
        'reading': {'warning': 12.0, 'overdue': 16.0},
    },
}

# 汇总TAT阈值（总周转时间，从取材到阅片完成）
TAT_SUMMARY_THRESHOLDS = {
    'normal_hours': 48.0,    # 48小时内完成视为正常
    'warning_hours': 72.0,   # 超过72小时开始警告
    'overdue_hours': 96.0,   # 超过96小时视为超时
}


def get_threshold_for_stage(
    stage_code: str,
    default_threshold: float,
    hospital_override: Optional[Dict] = None
) -> Dict[str, float]:
    """
    获取环节的阈值配置

    Args:
        stage_code: 环节代码
        default_threshold: 默认阈值（小时）
        hospital_override: 医院特定覆盖配置

    Returns:
        包含 'warning' 和 'overdue' 的字典
    """
    # 检查是否有医院特定覆盖
    if hospital_override and stage_code in hospital_override:
        override = hospital_override[stage_code]
        return {
            'warning': override.get('warning', default_threshold * 1.5),
            'overdue': override.get('overdue', default_threshold * 2.0),
        }

    # 检查是否有绝对阈值配置
    if stage_code in THRESHOLD_CONFIG['absolute']:
        abs_threshold = THRESHOLD_CONFIG['absolute'][stage_code]
        return {
            'warning': abs_threshold['warning'],
            'overdue': abs_threshold['overdue'],
        }

    # 默认：按比例计算
    config = THRESHOLD_CONFIG['default']
    return {
        'warning': default_threshold * config[ThresholdLevel.WARNING.value],
        'overdue': default_threshold * config[ThresholdLevel.OVERDUE.value],
    }


def evaluate_tat(elapsed_hours: float, threshold: Dict[str, float]) -> ThresholdLevel:
    """
    评估TAT是否超时

    Args:
        elapsed_hours: 已耗时（小时）
        threshold: 阈值配置

    Returns:
        ThresholdLevel: normal / warning / overdue
    """
    if elapsed_hours <= threshold['warning']:
        return ThresholdLevel.NORMAL
    elif elapsed_hours <= threshold['overdue']:
        return ThresholdLevel.WARNING
    else:
        return ThresholdLevel.OVERDUE


TAT_THRESHOLDS = THRESHOLD_CONFIG