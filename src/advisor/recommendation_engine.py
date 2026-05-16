"""
整改建议生成器（规则引擎）
基于规则的整改建议生成，根据告警类型生成科室级整改建议清单
不含LLM，纯规则实现
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional
from datetime import datetime

from src.engine.alert_generator import AlertEvent


@dataclass
class Recommendation:
    """整改建议"""
    problem_description: str       # 问题描述
    possible_causes: List[str]    # 可能原因列表
    suggested_actions: List[str]   # 建议检查项
    priority: str                # high / medium / low
    stage_code: str               # 关联的环节代码
    alert_level: str              # 关联的告警级别

    def to_dict(self) -> dict:
        return {
            "problem_description": self.problem_description,
            "possible_causes": self.possible_causes,
            "suggested_actions": self.suggested_actions,
            "priority": self.priority,
            "stage_code": self.stage_code,
            "alert_level": self.alert_level,
        }


@dataclass
class DeptReport:
    """科室级整改报告"""
    hospital_id: str
    hospital_name: str
    dept: str
    generated_at: str
    recommendations: List[Recommendation] = field(default_factory=list)
    alert_summary: Dict[str, int] = field(default_factory=dict)
    total_specimens: int = 0
    overdue_count: int = 0
    warning_count: int = 0

    def to_dict(self) -> dict:
        return {
            "hospital_id": self.hospital_id,
            "hospital_name": self.hospital_name,
            "dept": self.dept,
            "generated_at": self.generated_at,
            "recommendations": [r.to_dict() for r in self.recommendations],
            "alert_summary": self.alert_summary,
            "total_specimens": self.total_specimens,
            "overdue_count": self.overdue_count,
            "warning_count": self.warning_count,
        }


class RecommendationEngine:
    """整改建议规则引擎"""

    # 规则库：环节超时 -> 可能原因和建议
    STAGE_RULES = {
        'COLLECTION': {
            'overdue': {
                'causes': [
                    '取材医师不在岗',
                    '取材室设备故障',
                    '手术标本大批量送达',
                    '标本记录系统故障'
                ],
                'actions': [
                    '检查取材医师今日排班表',
                    '检查取材室设备（切片机、冷台）是否正常',
                    '查看今日手术安排，确认是否有大批量标本',
                    '检查LIS系统标本录入是否正常'
                ],
                'priority': 'high'
            },
            'warning': {
                'causes': [
                    '取材医师临时离开',
                    '取材工作量较大'
                ],
                'actions': [
                    '确认取材医师在岗状态',
                    '检查是否有批量标本等待处理'
                ],
                'priority': 'medium'
            }
        },
        'FIXATION': {
            'overdue': {
                'causes': [
                    '固定液补给不足',
                    '固定时间超时',
                    '固定设备故障',
                    '大批量组织样本积压'
                ],
                'actions': [
                    '检查固定液剩余量（福尔马林等）',
                    '检查固定设备（固定仪）运行状态',
                    '确认固定环节操作规范执行情况',
                    '查看是否有大批量组织样本同时处理'
                ],
                'priority': 'high'
            },
            'warning': {
                'causes': [
                    '固定液接近耗尽',
                    '固定环节略有积压'
                ],
                'actions': [
                    '检查固定液库存量',
                    '确认固定流程是否顺畅'
                ],
                'priority': 'medium'
            }
        },
        'DEHYDRATION': {
            'overdue': {
                'causes': [
                    '脱水机故障或停机',
                    '脱水试剂（乙醇、二甲苯等）耗尽',
                    '脱水机预约排队过长',
                    '脱水机维护不到位'
                ],
                'actions': [
                    '检查脱水机运行状态和故障日志',
                    '检查脱水试剂（乙醇、二甲苯、石蜡）剩余量',
                    '查看脱水机预约队列，确认积压量',
                    '检查脱水机最近维护记录'
                ],
                'priority': 'high'
            },
            'warning': {
                'causes': [
                    '脱水试剂接近耗尽',
                    '脱水环节工作量增加'
                ],
                'actions': [
                    '检查脱水试剂库存',
                    '确认脱水机工作节奏'
                ],
                'priority': 'medium'
            }
        },
        'EMBEDDING': {
            'overdue': {
                'causes': [
                    '包埋机故障或石蜡不足',
                    '包埋工作人员排班不足',
                    '包埋环节积压过多',
                    '组织块过大需要特殊处理'
                ],
                'actions': [
                    '检查包埋机运行状态和石蜡剩余量',
                    '检查包埋工作人员排班',
                    '查看包埋环节积压的标本数量',
                    '确认组织块大小是否超出常规'
                ],
                'priority': 'high'
            },
            'warning': {
                'causes': [
                    '包埋环节工作量增加',
                    '包埋材料略有不足'
                ],
                'actions': [
                    '检查包埋工作人员状态',
                    '确认石蜡和包埋材料库存'
                ],
                'priority': 'medium'
            }
        },
        'SECTIONING': {
            'overdue': {
                'causes': [
                    '切片机刀片耗尽或故障',
                    '切片技师排班不足',
                    '切片工作量过大',
                    '切片机需要维护'
                ],
                'actions': [
                    '检查切片机刀片剩余量',
                    '检查切片机（切片机、摊片机、烤片机）运行状态',
                    '检查切片技师今日排班',
                    '查看待切片组织块积压量'
                ],
                'priority': 'high'
            },
            'warning': {
                'causes': [
                    '切片工作量增加',
                    '刀片即将耗尽'
                ],
                'actions': [
                    '检查刀片库存',
                    '确认切片技师工作状态'
                ],
                'priority': 'medium'
            }
        },
        'STAINING': {
            'overdue': {
                'causes': [
                    '染色机故障或试剂耗尽',
                    '染色流程出现异常',
                    '大批量切片同时染色',
                    '染色设备维护不到位'
                ],
                'actions': [
                    '检查染色机运行状态和试剂剩余量',
                    '检查染色试剂（苏木素、伊红等）库存',
                    '查看是否有大批量切片同时染色',
                    '检查染色机最近维护记录'
                ],
                'priority': 'high'
            },
            'warning': {
                'causes': [
                    '染色试剂即将耗尽',
                    '染色环节略有积压'
                ],
                'actions': [
                    '检查染色试剂库存',
                    '确认染色流程是否顺畅'
                ],
                'priority': 'medium'
            }
        },
        'REVIEWING': {
            'overdue': {
                'causes': [
                    '病理医师工作负载过重',
                    '病理医师排班不足',
                    '疑难病例需要会诊',
                    '报告发布系统故障'
                ],
                'actions': [
                    '检查病理医师今日工作量和排班',
                    '查看是否有疑难病例需要会诊',
                    '检查报告发布系统（LIS/病理系统）是否正常',
                    '确认是否有大量历史报告积压'
                ],
                'priority': 'high'
            },
            'warning': {
                'causes': [
                    '病理医师工作量较大',
                    '报告审核流程略有延迟'
                ],
                'actions': [
                    '检查病理医师当前工作状态',
                    '确认报告审核流程是否顺畅'
                ],
                'priority': 'medium'
            }
        }
    }

    # 总TAT超时规则
    TOTAL_TAT_RULES = {
        'overdue': {
            'causes': [
                '多个环节出现延误',
                '设备故障导致系统性延迟',
                '人员排班不足',
                '大批量标本集中到达'
            ],
            'actions': [
                '查看各环节TAT分布，确认瓶颈环节',
                '检查是否有设备故障或维护',
                '检查人员排班是否充足',
                '确认近期手术量是否异常增加'
            ],
            'priority': 'high'
        }
    }

    # SPC漂移规则
    SPC_DRIFT_RULES = {
        'causes': [
            '设备老化或故障',
            '试剂质量不稳定',
            '人员操作变更',
            '流程变更未同步'
        ],
        'actions': [
            '检查该环节设备运行状态和维护记录',
            '检查试剂批次和质量稳定性',
            '确认最近是否有操作人员变更',
            '查看是否有流程变更未及时通知'
        ],
        'priority': 'high'
    }

    def __init__(self):
        pass

    def generate_recommendation(
        self,
        alert: AlertEvent
    ) -> Recommendation:
        """
        根据告警生成整改建议

        Args:
            alert: 告警事件

        Returns:
            Recommendation: 整改建议
        """
        # 判断是总TAT超时还是环节超时
        if alert.stage_code == 'TOTAL':
            rules = self.TOTAL_TAT_RULES.get('overdue', {})
            problem = f"标本总TAT超时（{alert.current_tat_hours:.1f}h > 96h）"
        elif alert.is_spc_triggered:
            rules = self.SPC_DRIFT_RULES
            problem = f"SPC控制图检测到「{alert.stage_name}」环节系统性漂移"
        else:
            stage_rules = self.STAGE_RULES.get(alert.stage_code, {})
            if alert.alert_level == 'critical' or alert.alert_level == 'overdue':
                rules = stage_rules.get('overdue', stage_rules.get('warning', {}))
            else:
                rules = stage_rules.get('warning', {})

            over_hours = alert.current_tat_hours - alert.threshold_hours if alert.current_tat_hours else 0
            problem = f"环节「{alert.stage_name}」超时（超出阈值{over_hours:.1f}h）"

        return Recommendation(
            problem_description=problem,
            possible_causes=rules.get('causes', ['未知原因，需要现场调查']),
            suggested_actions=rules.get('actions', ['检查该环节设备和人员状态']),
            priority=rules.get('priority', 'medium'),
            stage_code=alert.stage_code,
            alert_level=alert.alert_level
        )

    def generate_recommendations_from_alerts(
        self,
        alerts: List[AlertEvent]
    ) -> List[Recommendation]:
        """
        从告警列表生成整改建议列表

        Args:
            alerts: 告警事件列表

        Returns:
            List[Recommendation]: 整改建议列表
        """
        recommendations = []

        for alert in alerts:
            # 只处理warning级别及以上的告警
            if alert.alert_level in ('warning', 'critical', 'overdue'):
                rec = self.generate_recommendation(alert)
                recommendations.append(rec)

        # 按优先级排序
        priority_order = {'high': 0, 'medium': 1, 'low': 2}
        return sorted(
            recommendations,
            key=lambda r: priority_order.get(r.priority, 2)
        )


class DeptReportBuilder:
    """科室级整改报告生成器"""

    def __init__(self):
        self.recommendation_engine = RecommendationEngine()

    def build_report(
        self,
        hospital_id: str,
        hospital_name: str,
        dept: str,
        alerts: List[AlertEvent],
        total_specimens: int = 0
    ) -> DeptReport:
        """
        构建科室级整改报告

        Args:
            hospital_id: 医院ID
            hospital_name: 医院名称
            dept: 科室
            alerts: 告警列表
            total_specimens: 总标本数

        Returns:
            DeptReport: 科室整改报告
        """
        report = DeptReport(
            hospital_id=hospital_id,
            hospital_name=hospital_name,
            dept=dept,
            generated_at=datetime.now().isoformat(),
            total_specimens=total_specimens
        )

        # 生成告警摘要
        overdue_count = 0
        warning_count = 0

        for alert in alerts:
            if alert.alert_level == 'critical' or alert.alert_level == 'overdue':
                overdue_count += 1
            elif alert.alert_level == 'warning':
                warning_count += 1

        report.overdue_count = overdue_count
        report.warning_count = warning_count
        report.alert_summary = {
            'critical': sum(1 for a in alerts if a.alert_level == 'critical'),
            'warning': sum(1 for a in alerts if a.alert_level == 'warning'),
            'info': sum(1 for a in alerts if a.alert_level == 'info'),
        }

        # 生成整改建议
        recommendations = self.recommendation_engine.generate_recommendations_from_alerts(alerts)
        report.recommendations = recommendations

        return report

    def build_reports_by_hospital(
        self,
        alerts: List[AlertEvent],
        specimens_by_hospital: Dict[str, List[dict]]
    ) -> List[DeptReport]:
        """
        按医院生成整改报告

        Args:
            alerts: 告警列表
            specimens_by_hospital: 按医院分组的标本数据

        Returns:
            List[DeptReport]: 各医院整改报告列表
        """
        # 按医院分组告警
        alerts_by_hospital: Dict[str, List[AlertEvent]] = {}
        hospital_names: Dict[str, str] = {}

        for alert in alerts:
            if alert.hospital_id not in alerts_by_hospital:
                alerts_by_hospital[alert.hospital_id] = []
            alerts_by_hospital[alert.hospital_id].append(alert)

            # 获取医院名称（从标本数据）
            if alert.hospital_name:
                hospital_names[alert.hospital_id] = alert.hospital_name

        # 生成各医院报告
        reports = []
        for hospital_id, hospital_alerts in alerts_by_hospital.items():
            specimens = specimens_by_hospital.get(hospital_id, [])
            report = self.build_report(
                hospital_id=hospital_id,
                hospital_name=hospital_names.get(hospital_id, hospital_id),
                dept='病理科',
                alerts=hospital_alerts,
                total_specimens=len(specimens)
            )
            reports.append(report)

        return reports

    def to_markdown(self, report: DeptReport) -> str:
        """
        将报告转换为Markdown格式

        Args:
            report: 科室整改报告

        Returns:
            str: Markdown格式字符串
        """
        lines = [
            f"# {report.dept} 整改建议报告",
            f"",
            f"**医院**: {report.hospital_name}",
            f"**生成时间**: {report.generated_at}",
            f"**总标本数**: {report.total_specimens}",
            f"",
            f"## 告警摘要",
            f"",
            f"| 告警级别 | 数量 |",
            f"|----------|------|",
            f"| Critical | {report.alert_summary.get('critical', 0)} |",
            f"| Warning | {report.alert_summary.get('warning', 0)} |",
            f"| Info | {report.alert_summary.get('info', 0)} |",
            f"",
            f"**超时标本数**: {report.overdue_count}",
            f"**警告标本数**: {report.warning_count}",
            f"",
            f"## 整改建议",
            f"",
        ]

        if not report.recommendations:
            lines.append("*暂无需要整改的问题*")
        else:
            for i, rec in enumerate(report.recommendations, 1):
                lines.append(f"### {i}. {rec.problem_description}")
                lines.append(f"")
                lines.append(f"**优先级**: {rec.priority.upper()}")
                lines.append(f"")
                lines.append(f"**可能原因**:")
                for cause in rec.possible_causes:
                    lines.append(f"- {cause}")
                lines.append(f"")
                lines.append(f"**建议检查项**:")
                for action in rec.suggested_actions:
                    lines.append(f"- {action}")
                lines.append(f"")

        return "\n".join(lines)