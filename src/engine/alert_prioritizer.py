"""
告警优先级排序器
按科室/告警级别/患者紧急度排序告警
"""

from typing import List, Dict, Optional
from datetime import datetime

from src.engine.alert_generator import AlertEvent


class AlertPrioritizer:
    """告警优先级排序器"""

    # 告警级别优先级（数字越小优先级越高）
    LEVEL_PRIORITY = {
        'critical': 1,
        'warning': 2,
        'info': 3,
    }

    def __init__(self):
        pass

    def prioritize(
        self,
        alerts: List[AlertEvent],
        sort_by: str = 'level',
        hospital_filter: Optional[str] = None,
        dept_filter: Optional[str] = None,
        min_level: Optional[str] = None
    ) -> List[AlertEvent]:
        """
        对告警进行优先级排序

        Args:
            alerts: 告警列表
            sort_by: 排序方式
                - 'level': 按告警级别排序
                - 'hospital': 按医院排序
                - 'dept': 按科室排序
                - 'time': 按时间排序（最新的优先）
                - 'specimen_id': 按标本ID排序
            hospital_filter: 医院过滤器
            dept_filter: 科室过滤器
            min_level: 最低告警级别（只显示该级别及以上的告警）

        Returns:
            List[AlertEvent]: 排序后的告警列表
        """
        filtered = self._apply_filters(
            alerts,
            hospital_filter=hospital_filter,
            dept_filter=dept_filter,
            min_level=min_level
        )

        if sort_by == 'level':
            # 按告警级别 + 时间排序
            return sorted(
                filtered,
                key=lambda a: (
                    self.LEVEL_PRIORITY.get(a.alert_level, 99),
                    a.timestamp
                )
            )
        elif sort_by == 'hospital':
            # 按医院 + 级别排序
            return sorted(
                filtered,
                key=lambda a: (
                    a.hospital_id,
                    self.LEVEL_PRIORITY.get(a.alert_level, 99),
                    a.timestamp
                )
            )
        elif sort_by == 'dept':
            # 按科室 + 级别排序
            return sorted(
                filtered,
                key=lambda a: (
                    a.dept,
                    self.LEVEL_PRIORITY.get(a.alert_level, 99),
                    a.timestamp
                )
            )
        elif sort_by == 'time':
            # 按时间排序（最新的优先）
            return sorted(
                filtered,
                key=lambda a: a.timestamp,
                reverse=True
            )
        elif sort_by == 'specimen_id':
            # 按标本ID排序
            return sorted(
                filtered,
                key=lambda a: a.specimen_id
            )
        else:
            return filtered

    def group_by_hospital(
        self,
        alerts: List[AlertEvent]
    ) -> Dict[str, List[AlertEvent]]:
        """
        按医院分组告警

        Args:
            alerts: 告警列表

        Returns:
            Dict[str, List[AlertEvent]]: {hospital_id: [alerts]}
        """
        grouped: Dict[str, List[AlertEvent]] = {}

        for alert in alerts:
            hospital_id = alert.hospital_id
            if hospital_id not in grouped:
                grouped[hospital_id] = []
            grouped[hospital_id].append(alert)

        return grouped

    def group_by_dept(
        self,
        alerts: List[AlertEvent]
    ) -> Dict[str, List[AlertEvent]]:
        """
        按科室分组告警

        Args:
            alerts: 告警列表

        Returns:
            Dict[str, List[AlertEvent]]: {dept: [alerts]}
        """
        grouped: Dict[str, List[AlertEvent]] = {}

        for alert in alerts:
            dept = alert.dept
            if dept not in grouped:
                grouped[dept] = []
            grouped[dept].append(alert)

        return grouped

    def group_by_stage(
        self,
        alerts: List[AlertEvent]
    ) -> Dict[str, List[AlertEvent]]:
        """
        按环节分组告警

        Args:
            alerts: 告警列表

        Returns:
            Dict[str, List[AlertEvent]]: {stage_code: [alerts]}
        """
        grouped: Dict[str, List[AlertEvent]] = {}

        for alert in alerts:
            stage_code = alert.stage_code
            if stage_code not in grouped:
                grouped[stage_code] = []
            grouped[stage_code].append(alert)

        return grouped

    def get_summary(
        self,
        alerts: List[AlertEvent]
    ) -> Dict[str, int]:
        """
        获取告警摘要统计

        Args:
            alerts: 告警列表

        Returns:
            Dict: 包含各级别告警数量的统计
        """
        summary = {
            'total': len(alerts),
            'critical': 0,
            'warning': 0,
            'info': 0,
            'by_hospital': {},
            'by_dept': {},
            'by_stage': {},
            'spc_triggered': 0,
        }

        for alert in alerts:
            # 按级别统计
            if alert.alert_level == 'critical':
                summary['critical'] += 1
            elif alert.alert_level == 'warning':
                summary['warning'] += 1
            elif alert.alert_level == 'info':
                summary['info'] += 1

            # 按医院统计
            if alert.hospital_id not in summary['by_hospital']:
                summary['by_hospital'][alert.hospital_id] = 0
            summary['by_hospital'][alert.hospital_id] += 1

            # 按科室统计
            if alert.dept not in summary['by_dept']:
                summary['by_dept'][alert.dept] = 0
            summary['by_dept'][alert.dept] += 1

            # 按环节统计
            if alert.stage_code not in summary['by_stage']:
                summary['by_stage'][alert.stage_code] = 0
            summary['by_stage'][alert.stage_code] += 1

            # SPC触发统计
            if alert.is_spc_triggered:
                summary['spc_triggered'] += 1

        return summary

    def _apply_filters(
        self,
        alerts: List[AlertEvent],
        hospital_filter: Optional[str] = None,
        dept_filter: Optional[str] = None,
        min_level: Optional[str] = None
    ) -> List[AlertEvent]:
        """
        应用过滤器

        Args:
            alerts: 告警列表
            hospital_filter: 医院过滤器
            dept_filter: 科室过滤器
            min_level: 最低告警级别

        Returns:
            List[AlertEvent]: 过滤后的告警列表
        """
        filtered = alerts

        if hospital_filter:
            filtered = [a for a in filtered if a.hospital_id == hospital_filter]

        if dept_filter:
            filtered = [a for a in filtered if a.dept == dept_filter]

        if min_level:
            min_priority = self.LEVEL_PRIORITY.get(min_level, 99)
            filtered = [
                a for a in filtered
                if self.LEVEL_PRIORITY.get(a.alert_level, 99) <= min_priority
            ]

        return filtered

    def deduplicate(
        self,
        alerts: List[AlertEvent]
    ) -> List[AlertEvent]:
        """
        去除重复告警（同一标本同一环节只保留最高级别）

        Args:
            alerts: 告警列表

        Returns:
            List[AlertEvent]: 去重后的告警列表
        """
        # 按 (specimen_id, stage_code) 分组，每组只保留最高级别
        seen: Dict[str, AlertEvent] = {}

        for alert in alerts:
            key = f"{alert.specimen_id}:{alert.stage_code}"
            if key not in seen:
                seen[key] = alert
            else:
                # 如果新告警级别更高，替换
                existing_priority = self.LEVEL_PRIORITY.get(seen[key].alert_level, 99)
                new_priority = self.LEVEL_PRIORITY.get(alert.alert_level, 99)
                if new_priority < existing_priority:
                    seen[key] = alert

        return list(seen.values())