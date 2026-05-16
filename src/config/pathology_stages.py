"""
病理TAT七环节定义
取材 → 固定 → 脱水 → 包埋 → 切片 → 染色 → 阅片
"""

import json
import os
from typing import Dict, List, Optional

# 环节顺序（从1到7）
STAGE_ORDER = [
    'sampling',      # 1. 取材
    'fixation',      # 2. 固定
    'dehydration',   # 3. 脱水
    'embedding',      # 4. 包埋
    'sectioning',     # 5. 切片
    'staining',       # 6. 染色
    'reading',        # 7. 阅片
]

# 配置文件路径
_CONFIG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'config')
_THRESHOLDS_FILE = os.path.join(_CONFIG_DIR, 'thresholds.json')
_SPC_CONFIG_FILE = os.path.join(_CONFIG_DIR, 'spc_config.json')

# 缓存配置数据的全局变量
_cached_thresholds: Optional[Dict] = None
_cached_spc_config: Optional[Dict] = None
_config_last_modified: float = 0

# 各环节详细信息
PATHOLOGY_STAGES: List[Dict] = [
    {
        'stage_id': 1,
        'stage_code': 'sampling',
        'stage_name': '取材',
        'default_threshold_hours': 4.0,
        'description': '从患者身上获取组织样本，包括外科手术取材、穿刺活检、内镜活检等',
    },
    {
        'stage_id': 2,
        'stage_code': 'fixation',
        'stage_name': '固定',
        'default_threshold_hours': 6.0,
        'description': '用福尔马林等固定液对组织进行固定，防止组织腐败和细胞自溶',
    },
    {
        'stage_id': 3,
        'stage_code': 'dehydration',
        'stage_name': '脱水',
        'default_threshold_hours': 8.0,
        'description': '用梯度酒精对组织进行脱水处理，为后续包埋做准备',
    },
    {
        'stage_id': 4,
        'stage_code': 'embedding',
        'stage_name': '包埋',
        'default_threshold_hours': 4.0,
        'description': '将脱水后的组织用石蜡包埋，制成组织块以便切片',
    },
    {
        'stage_id': 5,
        'stage_code': 'sectioning',
        'stage_name': '切片',
        'default_threshold_hours': 4.0,
        'description': '用切片机将石蜡块切成3-5微米的薄片，贴附在载玻片上',
    },
    {
        'stage_id': 6,
        'stage_code': 'staining',
        'stage_name': '染色',
        'default_threshold_hours': 6.0,
        'description': '对切片进行HE染色（苏木素-伊红染色），使细胞和组织结构着色便于观察',
    },
    {
        'stage_id': 7,
        'stage_code': 'reading',
        'stage_name': '阅片',
        'default_threshold_hours': 8.0,
        'description': '病理医师在显微镜下观察切片，书写病理诊断报告',
    },
]

# 转换为字典便于按code查找
STAGE_BY_CODE: Dict[str, Dict] = {stage['stage_code']: stage for stage in PATHOLOGY_STAGES}
STAGE_BY_ID: Dict[int, Dict] = {stage['stage_id']: stage for stage in PATHOLOGY_STAGES}


def get_stage_info(stage_code: str) -> Dict:
    """根据环节代码获取环节信息"""
    return STAGE_BY_CODE.get(stage_code, {})


def get_stage_name(stage_code: str) -> str:
    """获取环节名称"""
    return STAGE_BY_CODE.get(stage_code, {}).get('stage_name', stage_code)


def get_default_threshold(stage_code: str) -> float:
    """获取环节默认阈值（小时）"""
    return STAGE_BY_CODE.get(stage_code, {}).get('default_threshold_hours', 8.0)


def load_thresholds_config(force_reload: bool = False) -> Dict:
    """
    从JSON文件加载TAT阈值配置，支持热更新

    Args:
        force_reload: 是否强制重新加载（忽略缓存）

    Returns:
        阈值配置字典
    """
    global _cached_thresholds, _config_last_modified

    if _cached_thresholds is None or force_reload:
        if os.path.exists(_THRESHOLDS_FILE):
            mtime = os.path.getmtime(_THRESHOLDS_FILE)
            if force_reload or mtime > _config_last_modified:
                try:
                    with open(_THRESHOLDS_FILE, 'r', encoding='utf-8') as f:
                        _cached_thresholds = json.load(f)
                    _config_last_modified = mtime
                except (json.JSONDecodeError, IOError):
                    _cached_thresholds = _get_default_thresholds()
        else:
            _cached_thresholds = _get_default_thresholds()

    return _cached_thresholds


def load_spc_config(force_reload: bool = False) -> Dict:
    """
    从JSON文件加载SPC配置，支持热更新

    Args:
        force_reload: 是否强制重新加载

    Returns:
        SPC配置字典
    """
    global _cached_spc_config

    if _cached_spc_config is None or force_reload:
        if os.path.exists(_SPC_CONFIG_FILE):
            try:
                with open(_SPC_CONFIG_FILE, 'r', encoding='utf-8') as f:
                    _cached_spc_config = json.load(f)
            except (json.JSONDecodeError, IOError):
                _cached_spc_config = _get_default_spc_config()
        else:
            _cached_spc_config = _get_default_spc_config()

    return _cached_spc_config


def _get_default_thresholds() -> Dict:
    """获取默认阈值配置（当文件不存在时）"""
    return {
        'default_thresholds': {
            'sampling': {'warning': 6.0, 'overdue': 8.0},
            'fixation': {'warning': 9.0, 'overdue': 12.0},
            'dehydration': {'warning': 12.0, 'overdue': 16.0},
            'embedding': {'warning': 6.0, 'overdue': 8.0},
            'sectioning': {'warning': 6.0, 'overdue': 8.0},
            'staining': {'warning': 9.0, 'overdue': 12.0},
            'reading': {'warning': 12.0, 'overdue': 16.0}
        },
        'summary_thresholds': {
            'normal_hours': 48.0,
            'warning_hours': 72.0,
            'overdue_hours': 96.0
        }
    }


def _get_default_spc_config() -> Dict:
    """获取默认SPC配置"""
    return {
        'ewma': {
            'lambda': 0.3,
            'sigma_multiplier': 3.0,
            'control_limit_factor': 3.0
        },
        'min_samples_for_spc': 10
    }


def get_threshold_for_stage(stage_code: str, hospital: Optional[str] = None) -> Dict[str, float]:
    """
    获取环节阈值，支持医院特定覆盖

    Args:
        stage_code: 环节代码
        hospital: 医院名称（可选）

    Returns:
        包含 'warning' 和 'overdue' 的字典
    """
    config = load_thresholds_config()
    default_thresholds = config.get('default_thresholds', {})

    if stage_code in default_thresholds:
        base_threshold = default_thresholds[stage_code]
    else:
        stage_info = STAGE_BY_CODE.get(stage_code, {})
        default_hours = stage_info.get('default_threshold_hours', 8.0)
        base_threshold = {
            'warning': default_hours * 1.5,
            'overdue': default_hours * 2.0
        }

    if hospital:
        hospitals_config = config.get('hospitals', {})
        hospital_config = hospitals_config.get(hospital, {})
        if hospital_config.get('override', False):
            stages_override = hospital_config.get('stages', {})
            if stage_code in stages_override:
                return stages_override[stage_code]

    return base_threshold


def show_config() -> str:
    """
    返回当前配置的字符串表示

    Returns:
        配置内容的字符串
    """
    thresholds = load_thresholds_config()
    spc_config = load_spc_config()

    lines = ['=== TAT阈值配置 ===']
    lines.append(f"配置文件: {_THRESHOLDS_FILE}")
    lines.append(f"默认阈值: {json.dumps(thresholds.get('default_thresholds', {}), ensure_ascii=False, indent=2)}")
    lines.append('')
    lines.append('=== SPC配置 ===')
    lines.append(f"配置文件: {_SPC_CONFIG_FILE}")
    lines.append(f"EWMA参数: lambda={spc_config.get('ewma', {}).get('lambda', 0.3)}")

    return '\n'.join(lines)