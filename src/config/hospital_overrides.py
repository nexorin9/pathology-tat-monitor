"""
医院特定阈值覆盖配置
3家医院的阈值覆盖配置
"""

from typing import Dict, Optional

# 3家医院的阈值覆盖配置
# 晨星医院（市一）：三甲医院，流程规范，允许更严格的阈值
# 明月医院（市二）：三乙医院，标准阈值
# 远山医院（县级）：二甲医院，允许更宽松的阈值

HOSPITAL_OVERRIDES: Dict[str, Dict] = {
    '晨星医院': {
        # 三甲医院：更严格的阈值（追求效率）
        'sampling': {'warning': 3.0, 'overdue': 5.0},
        'fixation': {'warning': 5.0, 'overdue': 8.0},
        'dehydration': {'warning': 7.0, 'overdue': 10.0},
        'embedding': {'warning': 3.5, 'overdue': 5.0},
        'sectioning': {'warning': 3.5, 'overdue': 5.0},
        'staining': {'warning': 5.0, 'overdue': 8.0},
        'reading': {'warning': 6.0, 'overdue': 10.0},
    },
    '明月医院': {
        # 三乙医院：标准阈值（与默认配置相近）
        'sampling': {'warning': 4.5, 'overdue': 6.0},
        'fixation': {'warning': 7.0, 'overdue': 10.0},
        'dehydration': {'warning': 9.0, 'overdue': 12.0},
        'embedding': {'warning': 4.5, 'overdue': 6.0},
        'sectioning': {'warning': 4.5, 'overdue': 6.0},
        'staining': {'warning': 7.0, 'overdue': 10.0},
        'reading': {'warning': 9.0, 'overdue': 12.0},
    },
    '远山医院': {
        # 县级二甲医院：更宽松的阈值（资源有限）
        'sampling': {'warning': 6.0, 'overdue': 8.0},
        'fixation': {'warning': 8.0, 'overdue': 12.0},
        'dehydration': {'warning': 12.0, 'overdue': 18.0},
        'embedding': {'warning': 6.0, 'overdue': 8.0},
        'sectioning': {'warning': 6.0, 'overdue': 8.0},
        'staining': {'warning': 8.0, 'overdue': 12.0},
        'reading': {'warning': 12.0, 'overdue': 18.0},
    },
}


def get_threshold(hospital: str, stage_code: str, default_threshold: float) -> Dict[str, float]:
    """
    获取医院特定阈值

    Args:
        hospital: 医院名称
        stage_code: 环节代码
        default_threshold: 默认阈值

    Returns:
        包含 'warning' 和 'overdue' 的字典
    """
    hospital_overrides = HOSPITAL_OVERRIDES.get(hospital, {})
    if stage_code in hospital_overrides:
        return hospital_overrides[stage_code]
    return {
        'warning': default_threshold * 1.5,
        'overdue': default_threshold * 2.0,
    }


def get_hospital_override(hospital: str) -> Optional[Dict]:
    """获取医院的覆盖配置，如果不存在返回None"""
    return HOSPITAL_OVERRIDES.get(hospital)