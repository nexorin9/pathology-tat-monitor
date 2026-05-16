"""
TAT汇总计算器
按科室/医院/日期聚合TAT统计数据
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict
from collections import defaultdict
from datetime import datetime

from src.engine.tat_calculator import SpecimenTATResult, StageTATResult
from src.config.tat_thresholds import ThresholdLevel


@dataclass
class StageSummary:
    """环节汇总统计"""
    stage_code: str
    stage_name: str
    count: int = 0
    missing_count: int = 0
    normal_count: int = 0
    warning_count: int = 0
    overdue_count: int = 0
    avg_elapsed_hours: Optional[float] = None
    max_elapsed_hours: Optional[float] = None
    min_elapsed_hours: Optional[float] = None
    total_elapsed_hours: float = 0.0

    def to_dict(self) -> dict:
        return {
            "stage_code": self.stage_code,
            "stage_name": self.stage_name,
            "count": self.count,
            "missing_count": self.missing_count,
            "normal_count": self.normal_count,
            "warning_count": self.warning_count,
            "overdue_count": self.overdue_count,
            "avg_elapsed_hours": round(self.avg_elapsed_hours, 2) if self.avg_elapsed_hours else None,
            "max_elapsed_hours": round(self.max_elapsed_hours, 2) if self.max_elapsed_hours else None,
            "min_elapsed_hours": round(self.min_elapsed_hours, 2) if self.min_elapsed_hours else None,
        }


@dataclass
class HospitalSummary:
    """医院汇总统计"""
    hospital_id: str
    total_specimens: int = 0
    complete_specimens: int = 0  # 所有环节都存在的标本
    overdue_specimens: int = 0   # 任意环节超时的标本
    warning_specimens: int = 0   # 任意环节警告的标本
    avg_total_tat_hours: Optional[float] = None
    stage_summaries: Dict[str, StageSummary] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "hospital_id": self.hospital_id,
            "total_specimens": self.total_specimens,
            "complete_specimens": self.complete_specimens,
            "overdue_specimens": self.overdue_specimens,
            "warning_specimens": self.warning_specimens,
            "avg_total_tat_hours": round(self.avg_total_tat_hours, 2) if self.avg_total_tat_hours else None,
            "stage_summaries": {k: v.to_dict() for k, v in self.stage_summaries.items()}
        }


@dataclass
class DateSummary:
    """日期汇总统计"""
    date: str  # YYYY-MM-DD格式
    total_specimens: int = 0
    overdue_count: int = 0
    warning_count: int = 0
    normal_count: int = 0
    avg_total_tat_hours: Optional[float] = None
    hospital_summaries: Dict[str, HospitalSummary] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "date": self.date,
            "total_specimens": self.total_specimens,
            "overdue_count": self.overdue_count,
            "warning_count": self.warning_count,
            "normal_count": self.normal_count,
            "avg_total_tat_hours": round(self.avg_total_tat_hours, 2) if self.avg_total_tat_hours else None,
            "hospital_summaries": {k: v.to_dict() for k, v in self.hospital_summaries.items()}
        }


class TATSummaryCalculator:
    """TAT汇总计算器"""

    def __init__(self):
        pass

    def summarize_by_hospital(
        self,
        results: List[SpecimenTATResult]
    ) -> Dict[str, HospitalSummary]:
        """
        按医院汇总TAT

        Args:
            results: TAT计算结果列表

        Returns:
            Dict[医院ID, HospitalSummary]
        """
        hospital_data: Dict[str, Dict] = defaultdict(lambda: {
            'specimens': [],
            'stage_stats': defaultdict(lambda: {
                'elapsed_list': [],
                'missing': 0,
                'normal': 0,
                'warning': 0,
                'overdue': 0
            })
        })

        for result in results:
            hospital_id = result.hospital_id
            hospital_data[hospital_id]['specimens'].append(result)

            # 统计各环节
            for stage_result in result.stage_results:
                stage_code = stage_result.stage_code
                stats = hospital_data[hospital_id]['stage_stats'][stage_code]

                if stage_result.is_missing:
                    stats['missing'] += 1
                else:
                    stats['elapsed_list'].append(stage_result.elapsed_hours)
                    if stage_result.status == ThresholdLevel.NORMAL:
                        stats['normal'] += 1
                    elif stage_result.status == ThresholdLevel.WARNING:
                        stats['warning'] += 1
                    elif stage_result.status == ThresholdLevel.OVERDUE:
                        stats['overdue'] += 1

        # 构建汇总结果
        summaries = {}
        for hospital_id, data in hospital_data.items():
            summary = HospitalSummary(hospital_id=hospital_id)
            summary.total_specimens = len(data['specimens'])

            total_tat_sum = 0.0
            total_tat_count = 0

            for result in data['specimens']:
                # 判断标本是否超时/警告
                has_overdue = any(
                    s.status == ThresholdLevel.OVERDUE
                    for s in result.stage_results if not s.is_missing
                )
                has_warning = any(
                    s.status == ThresholdLevel.WARNING
                    for s in result.stage_results if not s.is_missing
                )

                if has_overdue:
                    summary.overdue_specimens += 1
                if has_warning:
                    summary.warning_specimens += 1

                # 计算完整标本数
                if all(not s.is_missing for s in result.stage_results):
                    summary.complete_specimens += 1

                # 累加总TAT
                if result.total_tat_hours is not None:
                    total_tat_sum += result.total_tat_hours
                    total_tat_count += 1

            if total_tat_count > 0:
                summary.avg_total_tat_hours = total_tat_sum / total_tat_count

            # 构建环节汇总
            for stage_code, stats in data['stage_stats'].items():
                stage_summary = StageSummary(
                    stage_code=stage_code,
                    stage_name=stage_code,  # 后续可以映射名称
                    count=len(stats['elapsed_list']) + stats['missing'],
                    missing_count=stats['missing'],
                    normal_count=stats['normal'],
                    warning_count=stats['warning'],
                    overdue_count=stats['overdue']
                )

                if stats['elapsed_list']:
                    stage_summary.total_elapsed_hours = sum(stats['elapsed_list'])
                    stage_summary.avg_elapsed_hours = sum(stats['elapsed_list']) / len(stats['elapsed_list'])
                    stage_summary.max_elapsed_hours = max(stats['elapsed_list'])
                    stage_summary.min_elapsed_hours = min(stats['elapsed_list'])

                summary.stage_summaries[stage_code] = stage_summary

            summaries[hospital_id] = summary

        return summaries

    def summarize_by_date(
        self,
        results: List[SpecimenTATResult],
        date_field: str = "date"  # 目前未使用，预留
    ) -> Dict[str, DateSummary]:
        """
        按日期汇总TAT

        Args:
            results: TAT计算结果列表
            date_field: 日期字段名（预留）

        Returns:
            Dict[日期, DateSummary]
        """
        # 按日期分组
        date_data: Dict[str, List[SpecimenTATResult]] = defaultdict(list)

        for result in results:
            # 从标本ID提取日期（假设格式：SP-YYYYMMDD-XXX）
            # 或者从timeline的第一个环节时间获取
            # 这里暂时按标本ID前缀处理
            if result.specimen_id.startswith('SP-'):
                date_str = result.specimen_id[3:11]  # YYYYMMDD
                formatted_date = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}"
            else:
                formatted_date = datetime.now().strftime('%Y-%m-%d')

            date_data[formatted_date].append(result)

        # 构建汇总
        summaries = {}
        for date_str, date_results in date_data.items():
            summary = DateSummary(date=date_str)
            summary.total_specimens = len(date_results)

            # 按医院分组
            by_hospital = defaultdict(list)
            for r in date_results:
                by_hospital[r.hospital_id].append(r)

            for hospital_id, hosp_results in by_hospital.items():
                hosp_summary = HospitalSummary(hospital_id=hospital_id)
                hosp_summary.total_specimens = len(hosp_results)

                total_tat_sum = 0.0
                total_tat_count = 0

                for r in hosp_results:
                    has_overdue = any(
                        s.status == ThresholdLevel.OVERDUE
                        for s in r.stage_results if not s.is_missing
                    )
                    has_warning = any(
                        s.status == ThresholdLevel.WARNING
                        for s in r.stage_results if not s.is_missing
                    )

                    if has_overdue:
                        summary.overdue_count += 1
                        hosp_summary.overdue_specimens += 1
                    if has_warning:
                        summary.warning_count += 1
                        hosp_summary.warning_specimens += 1

                    if r.total_tat_hours is not None:
                        total_tat_sum += r.total_tat_hours
                        total_tat_count += 1

                if total_tat_count > 0:
                    summary.avg_total_tat_hours = total_tat_sum / total_tat_count
                    hosp_summary.avg_total_tat_hours = total_tat_sum / total_tat_count

                summary.hospital_summaries[hospital_id] = hosp_summary

            # 计算正常数
            summary.normal_count = summary.total_specimens - summary.overdue_count - summary.warning_count

            summaries[date_str] = summary

        return summaries

    def get_top_overdue_specimens(
        self,
        results: List[SpecimenTATResult],
        limit: int = 10,
        by_total_tat: bool = True
    ) -> List[SpecimenTATResult]:
        """
        获取超时最严重的标本列表

        Args:
            results: TAT计算结果列表
            limit: 返回数量
            by_total_tat: True按总TAT排序，False按超时刻节数排序

        Returns:
            List[SpecimenTATResult]: 超时标本列表
        """
        if by_total_tat:
            # 按总TAT降序
            sorted_results = sorted(
                [r for r in results if r.total_tat_hours is not None],
                key=lambda x: x.total_tat_hours,
                reverse=True
            )
        else:
            # 按超时刻节数降序
            sorted_results = sorted(
                results,
                key=lambda x: sum(
                    1 for s in x.stage_results
                    if s.status == ThresholdLevel.OVERDUE and not s.is_missing
                ),
                reverse=True
            )

        return sorted_results[:limit]


def aggregate_tat_summary(
    results: List[SpecimenTATResult]
) -> dict:
    """
    快速汇总接口

    Args:
        results: TAT计算结果列表

    Returns:
        dict: 包含医院汇总和总体统计的字典
    """
    calculator = TATSummaryCalculator()

    hospital_summaries = calculator.summarize_by_hospital(results)

    # 计算总体统计
    total_specimens = len(results)
    overdue_count = sum(1 for r in results if r.total_status == ThresholdLevel.OVERDUE)
    warning_count = sum(1 for r in results if r.total_status == ThresholdLevel.WARNING)
    normal_count = total_specimens - overdue_count - warning_count

    total_tat_values = [r.total_tat_hours for r in results if r.total_tat_hours is not None]
    avg_total_tat = sum(total_tat_values) / len(total_tat_values) if total_tat_values else None

    return {
        "total_specimens": total_specimens,
        "normal_count": normal_count,
        "warning_count": warning_count,
        "overdue_count": overdue_count,
        "avg_total_tat_hours": round(avg_total_tat, 2) if avg_total_tat else None,
        "hospital_summaries": {k: v.to_dict() for k, v in hospital_summaries.items()}
    }