"""
时序对齐引擎 - Timeline Builder
将LIS各环节时间戳按标本ID串联，构建完整流转链
"""

from dataclasses import dataclass, field
from typing import Optional, List
from datetime import datetime


@dataclass
class SpecimenStage:
    """单个环节的时间戳记录"""
    stage_code: str
    stage_name: str
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    elapsed_hours: Optional[float] = None

    def is_missing(self) -> bool:
        """判断环节是否缺失（时间戳为null）"""
        return self.start_time is None and self.end_time is None

    def has_time_reversal(self, next_stage: 'SpecimenStage') -> bool:
        """检测时序矛盾：后环节时间早于前一环节"""
        if self.end_time and next_stage.start_time:
            return next_stage.start_time < self.end_time
        return False


@dataclass
class SpecimenTimeline:
    """单个标本的完整流转链"""
    specimen_id: str
    hospital_id: str
    patient_id: str
    order_id: str
    stages: List[SpecimenStage] = field(default_factory=list)
    missing_stages: List[str] = field(default_factory=list)
    time_reversals: List[dict] = field(default_factory=list)
    is_valid: bool = True
    validation_message: str = ""

    def get_stage(self, stage_code: str) -> Optional[SpecimenStage]:
        """根据环节代码获取环节记录"""
        for stage in self.stages:
            if stage.stage_code == stage_code:
                return stage
        return None

    def get_total_tat_hours(self) -> Optional[float]:
        """计算总TAT（第一个环节开始到最后环节结束）"""
        first_stage = self.stages[0] if self.stages else None
        last_stage = self.stages[-1] if self.stages else None

        if first_stage and last_stage:
            if first_stage.start_time and last_stage.end_time:
                delta = last_stage.end_time - first_stage.start_time
                return delta.total_seconds() / 3600
        return None

    def get_overdue_stages(self, thresholds: dict) -> List[SpecimenStage]:
        """获取超时环节列表"""
        overdue = []
        for stage in self.stages:
            if stage.elapsed_hours is not None:
                threshold = thresholds.get(stage.stage_code, 8.0)
                if stage.elapsed_hours > threshold:
                    overdue.append(stage)
        return overdue


# 环节代码标准化映射（病理系统使用大写，内部使用小写）
STAGE_CODE_MAP = {
    'COLLECTION': 'sampling',
    'FIXATION': 'fixation',
    'DEHYDRATION': 'dehydration',
    'EMBEDDING': 'embedding',
    'SECTIONING': 'sectioning',
    'STAINING': 'staining',
    'REVIEWING': 'reading',
}

STAGE_ORDER = ['sampling', 'fixation', 'dehydration', 'embedding', 'sectioning', 'staining', 'reading']


class TimelineBuilder:
    """时序构建器"""

    def __init__(self, stage_order: list = None):
        self.stage_order = stage_order or STAGE_ORDER

    def build(self, specimen_record: dict) -> SpecimenTimeline:
        """
        从标本记录构建时间线

        Args:
            specimen_record: 包含 pathology_stages 列表的标本记录

        Returns:
            SpecimenTimeline: 构建好的时间线对象
        """
        timeline = SpecimenTimeline(
            specimen_id=specimen_record.get("specimen_id", ""),
            hospital_id=specimen_record.get("hospital_id", ""),
            patient_id=specimen_record.get("patient_id", ""),
            order_id=specimen_record.get("order_id", "")
        )

        # 获取嵌套的 pathology_stages 列表
        pathology_stages = specimen_record.get("pathology_stages", [])

        # 建立 stage_code -> stage_record 的映射
        stage_map = {}
        for s in pathology_stages:
            raw_code = s.get("stage_code", "")
            normalized_code = STAGE_CODE_MAP.get(raw_code, raw_code.lower())
            stage_map[normalized_code] = s

        # 按标准顺序构建各环节
        for stage_code in self.stage_order:
            stage_data = stage_map.get(stage_code)

            if stage_data:
                start_str = stage_data.get("start_time")
                end_str = stage_data.get("end_time")

                start_time = self._parse_datetime(start_str) if start_str else None
                end_time = self._parse_datetime(end_str) if end_str else None

                elapsed = stage_data.get("elapsed_hours")
                if elapsed is None and start_time and end_time:
                    delta = end_time - start_time
                    elapsed = delta.total_seconds() / 3600

                stage = SpecimenStage(
                    stage_code=stage_code,
                    stage_name=stage_data.get("stage_name", stage_code),
                    start_time=start_time,
                    end_time=end_time,
                    elapsed_hours=elapsed
                )
            else:
                # 环节缺失
                stage = SpecimenStage(
                    stage_code=stage_code,
                    stage_name=stage_code,
                    start_time=None,
                    end_time=None,
                    elapsed_hours=None
                )
                timeline.missing_stages.append(stage_code)

            timeline.stages.append(stage)

        # 检测时序矛盾
        for i in range(len(timeline.stages) - 1):
            current = timeline.stages[i]
            next_stage = timeline.stages[i + 1]
            if current.has_time_reversal(next_stage):
                timeline.time_reversals.append({
                    "from_stage": current.stage_code,
                    "to_stage": next_stage.stage_code,
                    "from_end": current.end_time.isoformat() if current.end_time else None,
                    "to_start": next_stage.start_time.isoformat() if next_stage.start_time else None
                })

        # 验证整体有效性
        if timeline.time_reversals:
            timeline.is_valid = False
            timeline.validation_message = f"检测到{len(timeline.time_reversals)}处时序矛盾"
        elif timeline.missing_stages:
            timeline.validation_message = f"缺失{len(timeline.missing_stages)}个环节"

        return timeline

    def build_batch(self, specimen_records: list) -> list:
        """
        批量构建时间线

        Args:
            specimen_records: 标本记录列表

        Returns:
            list[SpecimenTimeline]: 时间线列表
        """
        return [self.build(record) for record in specimen_records]

    def _parse_datetime(self, dt_str: str) -> Optional[datetime]:
        """解析时间字符串"""
        if not dt_str:
            return None
        # 尝试多种格式，直接解析不做截断
        formats = [
            "%Y-%m-%dT%H:%M:%S.%f",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(dt_str, fmt)
            except (ValueError, TypeError):
                continue
        return None