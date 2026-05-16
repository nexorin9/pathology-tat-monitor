"""
TAT计算引擎
计算每个环节的耗时（小时），并与阈值对比判断状态（正常/警告/超时）
支持按环节累计TAT和单环节TAT两种视角
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict
from datetime import datetime

from src.config.pathology_stages import (
    STAGE_BY_CODE,
    get_default_threshold,
    STAGE_ORDER
)
from src.config.tat_thresholds import (
    get_threshold_for_stage,
    evaluate_tat,
    ThresholdLevel,
    TAT_SUMMARY_THRESHOLDS
)
from src.engine.timeline_builder import SpecimenTimeline, SpecimenStage


@dataclass
class StageTATResult:
    """单个环节TAT计算结果"""
    stage_code: str
    stage_name: str
    elapsed_hours: Optional[float]
    threshold_warning: float
    threshold_overdue: float
    status: ThresholdLevel
    is_missing: bool = False

    def to_dict(self) -> dict:
        return {
            "stage_code": self.stage_code,
            "stage_name": self.stage_name,
            "elapsed_hours": round(self.elapsed_hours, 2) if self.elapsed_hours is not None else None,
            "threshold_warning": self.threshold_warning,
            "threshold_overdue": self.threshold_overdue,
            "status": self.status.value,
            "is_missing": self.is_missing
        }


@dataclass
class SpecimenTATResult:
    """单个标本TAT计算结果"""
    specimen_id: str
    hospital_id: str
    patient_id: str
    order_id: str
    stage_results: List[StageTATResult] = field(default_factory=list)
    total_tat_hours: Optional[float] = None
    total_status: ThresholdLevel = ThresholdLevel.NORMAL
    cumulative_tat_hours: Optional[Dict[str, float]] = None  # 累计TAT（每个环节相对于取材开始）

    def to_dict(self) -> dict:
        return {
            "specimen_id": self.specimen_id,
            "hospital_id": self.hospital_id,
            "patient_id": self.patient_id,
            "order_id": self.order_id,
            "total_tat_hours": round(self.total_tat_hours, 2) if self.total_tat_hours is not None else None,
            "total_status": self.total_status.value,
            "stages": [s.to_dict() for s in self.stage_results],
            "cumulative_tat": {k: round(v, 2) for k, v in self.cumulative_tat_hours.items()} if self.cumulative_tat_hours else None
        }


class TATCalculator:
    """TAT计算器"""

    def __init__(self, hospital_overrides: Optional[Dict] = None):
        """
        初始化TAT计算器

        Args:
            hospital_overrides: 医院特定阈值覆盖配置
        """
        self.hospital_overrides = hospital_overrides or {}

    def calculate_stage_tat(
        self,
        stage: SpecimenStage,
        hospital_id: Optional[str] = None
    ) -> StageTATResult:
        """
        计算单个环节的TAT和状态

        Args:
            stage: 环节记录
            hospital_id: 医院ID（用于获取医院特定阈值）

        Returns:
            StageTATResult: 环节TAT结果
        """
        stage_info = STAGE_BY_CODE.get(stage.stage_code, {})
        default_threshold = stage_info.get('default_threshold_hours', 8.0)

        # 获取医院特定覆盖
        hospital_override = self.hospital_overrides.get(hospital_id, {}) if hospital_id else {}

        # 获取阈值
        threshold = get_threshold_for_stage(
            stage.stage_code,
            default_threshold,
            hospital_override
        )

        # 计算状态
        if stage.is_missing():
            status = ThresholdLevel.OVERDUE
            elapsed_hours = None
        elif stage.elapsed_hours is not None:
            status = evaluate_tat(stage.elapsed_hours, threshold)
            elapsed_hours = stage.elapsed_hours
        else:
            #有时间戳但没有计算elapsed_hours
            if stage.start_time and stage.end_time:
                elapsed_hours = (stage.end_time - stage.start_time).total_seconds() / 3600
                status = evaluate_tat(elapsed_hours, threshold)
            else:
                elapsed_hours = None
                status = ThresholdLevel.NORMAL

        return StageTATResult(
            stage_code=stage.stage_code,
            stage_name=stage.stage_name or stage_info.get('stage_name', stage.stage_code),
            elapsed_hours=elapsed_hours,
            threshold_warning=threshold['warning'],
            threshold_overdue=threshold['overdue'],
            status=status,
            is_missing=stage.is_missing()
        )

    def calculate_specimen_tat(
        self,
        timeline: SpecimenTimeline,
        hospital_id: Optional[str] = None
    ) -> SpecimenTATResult:
        """
        计算单个标本的TAT

        Args:
            timeline: 标本时间线
            hospital_id: 医院ID

        Returns:
            SpecimenTATResult: 标本TAT结果
        """
        result = SpecimenTATResult(
            specimen_id=timeline.specimen_id,
            hospital_id=timeline.hospital_id,
            patient_id=timeline.patient_id,
            order_id=timeline.order_id
        )

        # 计算各环节TAT
        for stage in timeline.stages:
            stage_result = self.calculate_stage_tat(stage, hospital_id or timeline.hospital_id)
            result.stage_results.append(stage_result)

        # 计算总TAT
        total_tat = timeline.get_total_tat_hours()
        result.total_tat_hours = total_tat

        if total_tat is not None:
            # 使用汇总阈值判断总状态
            if total_tat <= TAT_SUMMARY_THRESHOLDS['normal_hours']:
                result.total_status = ThresholdLevel.NORMAL
            elif total_tat <= TAT_SUMMARY_THRESHOLDS['warning_hours']:
                result.total_status = ThresholdLevel.WARNING
            else:
                result.total_status = ThresholdLevel.OVERDUE

        # 计算累计TAT（每个环节相对于取材开始）
        result.cumulative_tat_hours = self._calculate_cumulative_tat(timeline)

        return result

    def _calculate_cumulative_tat(self, timeline: SpecimenTimeline) -> Dict[str, float]:
        """
        计算累计TAT（每个环节相对于取材开始的时间）

        Args:
            timeline: 标本时间线

        Returns:
            dict: stage_code -> 累计小时数
        """
        cumulative = {}
        if not timeline.stages:
            return cumulative

        # 找到取材环节的开始时间作为基准
        first_stage = timeline.stages[0]
        if not first_stage.start_time:
            return cumulative

        base_time = first_stage.start_time

        for stage in timeline.stages:
            if stage.end_time:
                delta = stage.end_time - base_time
                cumulative[stage.stage_code] = delta.total_seconds() / 3600
            elif stage.start_time:
                delta = stage.start_time - base_time
                cumulative[stage.stage_code] = delta.total_seconds() / 3600

        return cumulative

    def calculate_batch(
        self,
        timelines: List[SpecimenTimeline],
        hospital_id: Optional[str] = None
    ) -> List[SpecimenTATResult]:
        """
        批量计算TAT

        Args:
            timelines: 时间线列表
            hospital_id: 医院ID

        Returns:
            List[SpecimenTATResult]: TAT结果列表
        """
        return [self.calculate_specimen_tat(t, hospital_id) for t in timelines]


def calculate_single_stage_elapsed(stage: SpecimenStage) -> Optional[float]:
    """
    辅助函数：计算单个环节的耗时

    Args:
        stage: 环节记录

    Returns:
        float: 耗时小时数，如果时间不完整则返回None
    """
    if stage.start_time and stage.end_time:
        delta = stage.end_time - stage.start_time
        return delta.total_seconds() / 3600
    return None