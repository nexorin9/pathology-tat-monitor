"""
对齐验证器 - Alignment Validator
验证标本时间线是否符合业务规则
"""

from typing import Optional
from src.engine.timeline_builder import SpecimenTimeline


class AlignmentValidator:
    """对齐验证器"""

    def __init__(self, require_all_stages: bool = False):
        """
        初始化验证器

        Args:
            require_all_stages: 是否要求所有环节都必须存在
        """
        self.require_all_stages = require_all_stages

    def validate(self, timeline: SpecimenTimeline) -> dict:
        """
        验证时间线

        Args:
            timeline: 标本时间线对象

        Returns:
            dict: 验证结果包含 is_valid, errors, warnings
        """
        result = {
            "is_valid": True,
            "errors": [],
            "warnings": []
        }

        # 检查缺失环节
        if timeline.missing_stages:
            if self.require_all_stages:
                result["is_valid"] = False
                result["errors"].append({
                    "type": "missing_stages",
                    "message": f"标本{timeline.specimen_id}缺失必要环节: {', '.join(timeline.missing_stages)}",
                    "stages": timeline.missing_stages
                })
            else:
                result["warnings"].append({
                    "type": "missing_stages",
                    "message": f"标本{timeline.specimen_id}缺失环节: {', '.join(timeline.missing_stages)}",
                    "stages": timeline.missing_stages
                })

        # 检查时序矛盾
        if timeline.time_reversals:
            result["is_valid"] = False
            for reversal in timeline.time_reversals:
                result["errors"].append({
                    "type": "time_reversal",
                    "message": f"标本{timeline.specimen_id}时序矛盾: {reversal['from_stage']}结束时间晚于{reversal['to_stage']}开始时间",
                    "from_stage": reversal["from_stage"],
                    "to_stage": reversal["to_stage"],
                    "from_end": reversal["from_end"],
                    "to_start": reversal["to_start"]
                })

        # 检查首尾环节
        if timeline.stages:
            first_stage = timeline.stages[0]
            last_stage = timeline.stages[-1]

            # 取材环节应该有开始时间
            if first_stage.stage_code == "sampling" and not first_stage.start_time:
                result["is_valid"] = False
                result["errors"].append({
                    "type": "missing_start",
                    "message": f"标本{timeline.specimen_id}缺少取材开始时间",
                    "stage": "sampling"
                })

            # 阅片环节应该有结束时间
            if last_stage.stage_code == "reading" and not last_stage.end_time:
                result["is_valid"] = False
                result["errors"].append({
                    "type": "missing_end",
                    "message": f"标本{timeline.specimen_id}缺少阅片结束时间",
                    "stage": "reading"
                })

        return result

    def validate_batch(self, timelines: list) -> dict:
        """
        批量验证时间线

        Args:
            timelines: 时间线列表

        Returns:
            dict: 批量验证结果
        """
        results = {
            "total": len(timelines),
            "valid": 0,
            "invalid": 0,
            "warnings": 0,
            "errors": [],
            "warnings_list": []
        }

        for timeline in timelines:
            validation = self.validate(timeline)
            if validation["is_valid"]:
                results["valid"] += 1
            else:
                results["invalid"] += 1
                results["errors"].extend(validation["errors"])

            if validation["warnings"]:
                results["warnings"] += 1
                results["warnings_list"].extend(validation["warnings"])

        return results


def get_timeline_statistics(timelines: list) -> dict:
    """
    获取时间线集合的统计信息

    Args:
        timelines: 时间线列表

    Returns:
        dict: 统计信息
    """
    stats = {
        "total_specimens": len(timelines),
        "complete_specimens": 0,  # 7环节完整
        "specimens_with_missing": 0,
        "specimens_with_reversal": 0,
        "stage_missing_counts": {},  # 各环节缺失次数
        "avg_total_tat_hours": None
    }

    total_tat = 0
    tat_count = 0

    for timeline in timelines:
        if not timeline.missing_stages:
            stats["complete_specimens"] += 1

        if timeline.missing_stages:
            stats["specimens_with_missing"] += 1
            for stage in timeline.missing_stages:
                stats["stage_missing_counts"][stage] = stats["stage_missing_counts"].get(stage, 0) + 1

        if timeline.time_reversals:
            stats["specimens_with_reversal"] += 1

        total_tat_val = timeline.get_total_tat_hours()
        if total_tat_val is not None:
            total_tat += total_tat_val
            tat_count += 1

    if tat_count > 0:
        stats["avg_total_tat_hours"] = round(total_tat / tat_count, 2)

    return stats