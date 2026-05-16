"""
科室级整改报告生成器
按科室聚合告警和问题，生成结构化的整改建议报告
"""

from typing import List, Dict, Optional
from datetime import datetime

from src.engine.alert_generator import AlertEvent
from src.advisor.recommendation_engine import (
    RecommendationEngine,
    Recommendation,
    DeptReportBuilder as BaseDeptReportBuilder,
)


class DeptReportBuilder:
    """科室级整改报告生成器（聚合版）"""

    def __init__(self):
        self.recommendation_engine = RecommendationEngine()

    def aggregate_stage_issues(
        self,
        alerts: List[AlertEvent]
    ) -> Dict[str, Dict]:
        """
        按环节聚合问题

        Args:
            alerts: 告警列表

        Returns:
            Dict[str, Dict]: stage_code -> {count, specimens, level}
        """
        stage_issues: Dict[str, Dict] = {}

        for alert in alerts:
            stage = alert.stage_code
            if stage not in stage_issues:
                stage_issues[stage] = {
                    'count': 0,
                    'specimens': [],
                    'max_level': 'info',
                    'stage_name': alert.stage_name
                }

            stage_issues[stage]['count'] += 1
            if alert.specimen_id not in stage_issues[stage]['specimens']:
                stage_issues[stage]['specimens'].append(alert.specimen_id)

            # 更新最高级别
            level_priority = {'critical': 0, 'warning': 1, 'info': 2}
            current_priority = level_priority.get(stage_issues[stage]['max_level'], 2)
            new_priority = level_priority.get(alert.alert_level, 2)
            if new_priority < current_priority:
                stage_issues[stage]['max_level'] = alert.alert_level

        return stage_issues

    def build_dept_report(
        self,
        hospital_id: str,
        hospital_name: str,
        dept: str,
        alerts: List[AlertEvent],
        total_specimens: int = 0,
        include_specimen_list: bool = True
    ) -> Dict:
        """
        构建科室级整改报告（字典格式，便于CLI输出）

        Args:
            hospital_id: 医院ID
            hospital_name: 医院名称
            dept: 科室
            alerts: 告警列表
            total_specimens: 总标本数
            include_specimen_list: 是否包含标本ID列表

        Returns:
            Dict: 科室整改报告（字典格式）
        """
        report = {
            'hospital_id': hospital_id,
            'hospital_name': hospital_name,
            'dept': dept,
            'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'total_specimens': total_specimens,
            'alert_summary': {
                'critical': sum(1 for a in alerts if a.alert_level == 'critical'),
                'warning': sum(1 for a in alerts if a.alert_level == 'warning'),
                'info': sum(1 for a in alerts if a.alert_level == 'info'),
                'total': len(alerts)
            },
            'overdue_count': sum(1 for a in alerts if a.alert_level in ('critical', 'overdue')),
            'warning_count': sum(1 for a in alerts if a.alert_level == 'warning'),
        }

        # 按环节聚合问题
        stage_issues = self.aggregate_stage_issues(alerts)
        report['stage_issues'] = stage_issues

        # 生成整改建议
        recommendations = self.recommendation_engine.generate_recommendations_from_alerts(alerts)
        report['recommendations'] = [r.to_dict() for r in recommendations]

        # 按环节分组告警详情
        alerts_by_stage: Dict[str, List[Dict]] = {}
        for alert in alerts:
            stage = alert.stage_code
            if stage not in alerts_by_stage:
                alerts_by_stage[stage] = []
            alert_dict = {
                'specimen_id': alert.specimen_id,
                'stage_name': alert.stage_name,
                'current_tat_hours': alert.current_tat_hours,
                'threshold_hours': alert.threshold_hours,
                'alert_level': alert.alert_level,
                'alert_reason': alert.alert_reason,
                'suggestion': alert.suggestion
            }
            if include_specimen_list:
                alerts_by_stage[stage].append(alert_dict)
            else:
                # 只保留统计信息
                pass

        report['alerts_by_stage'] = alerts_by_stage

        return report

    def build_reports_from_multiple_hospitals(
        self,
        alerts: List[AlertEvent],
        hospital_info: Dict[str, Dict]
    ) -> List[Dict]:
        """
        从多个医院的告警生成整改报告

        Args:
            alerts: 所有告警列表
            hospital_info: 医院信息 {hospital_id: {name, total_specimens}}

        Returns:
            List[Dict]: 各医院整改报告列表
        """
        # 按医院分组告警
        alerts_by_hospital: Dict[str, List[AlertEvent]] = {}

        for alert in alerts:
            if alert.hospital_id not in alerts_by_hospital:
                alerts_by_hospital[alert.hospital_id] = []
            alerts_by_hospital[alert.hospital_id].append(alert)

        # 生成各医院报告
        reports = []
        for hospital_id, hospital_alerts in alerts_by_hospital.items():
            info = hospital_info.get(hospital_id, {})
            report = self.build_dept_report(
                hospital_id=hospital_id,
                hospital_name=info.get('name', hospital_id),
                dept='病理科',
                alerts=hospital_alerts,
                total_specimens=info.get('total_specimens', 0)
            )
            reports.append(report)

        return reports

    def format_as_text(self, report: Dict) -> str:
        """
        将报告格式化为纯文本（用于CLI输出）

        Args:
            report: 科室整改报告（字典格式）

        Returns:
            str: 格式化文本
        """
        lines = []

        # 标题
        lines.append("=" * 60)
        lines.append(f"  {report['dept']} 整改建议报告")
        lines.append("=" * 60)
        lines.append(f"医院: {report['hospital_name']}")
        lines.append(f"生成时间: {report['generated_at']}")
        lines.append(f"总标本数: {report['total_specimens']}")
        lines.append("")

        # 告警摘要
        lines.append("【告警摘要】")
        summary = report['alert_summary']
        lines.append(f"  Critical: {summary['critical']} 条")
        lines.append(f"  Warning:  {summary['warning']} 条")
        lines.append(f"  Info:     {summary['info']} 条")
        lines.append(f"  总计:     {summary['total']} 条")
        lines.append(f"  超时数:   {report['overdue_count']} 条")
        lines.append(f"  警告数:   {report['warning_count']} 条")
        lines.append("")

        # 按环节分组的问题
        lines.append("【各环节问题汇总】")
        stage_issues = report.get('stage_issues', {})
        for stage_code, issue in stage_issues.items():
            stage_name = issue.get('stage_name', stage_code)
            count = issue['count']
            max_level = issue['max_level']
            level_icon = {'critical': '🔴', 'warning': '🟡', 'info': '🟢'}.get(max_level, '⚪')
            lines.append(f"  {level_icon} {stage_name}: {count} 条告警")
        lines.append("")

        # 整改建议
        lines.append("【整改建议】")
        recommendations = report.get('recommendations', [])
        if not recommendations:
            lines.append("  （暂无需要整改的问题）")
        else:
            for i, rec in enumerate(recommendations, 1):
                priority_icon = {'high': '🔴', 'medium': '🟡', 'low': '🟢'}.get(rec['priority'], '⚪')
                lines.append(f"  {i}. {priority_icon} {rec['problem_description']}")
                lines.append(f"     优先级: {rec['priority'].upper()}")
                if rec['possible_causes']:
                    lines.append(f"     可能原因:")
                    for cause in rec['possible_causes'][:3]:  # 最多显示3个原因
                        lines.append(f"       • {cause}")
                if rec['suggested_actions']:
                    lines.append(f"     建议检查:")
                    for action in rec['suggested_actions'][:3]:  # 最多显示3个操作
                        lines.append(f"       → {action}")
                lines.append("")

        return "\n".join(lines)