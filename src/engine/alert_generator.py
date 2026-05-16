"""
告警生成器
综合SPC状态和固定阈值，判断是否触发告警，生成告警事件列表
"""

from dataclasses import dataclass, field
from typing import List, Optional, Dict
from datetime import datetime

from src.config.tat_thresholds import ThresholdLevel
from src.engine.spc_engine import SPCStageResult


@dataclass
class AlertEvent:
    """告警事件"""
    specimen_id: str
    hospital_id: str
    hospital_name: str
    dept: str
    patient_id: str
    stage_code: str
    stage_name: str
    current_tat_hours: Optional[float]
    threshold_hours: float
    alert_level: str  # info / warning / critical
    alert_reason: str
    suggestion: str
    is_spc_triggered: bool = False
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> dict:
        return {
            "specimen_id": self.specimen_id,
            "hospital_id": self.hospital_id,
            "hospital_name": self.hospital_name,
            "dept": self.dept,
            "patient_id": self.patient_id,
            "stage_code": self.stage_code,
            "stage_name": self.stage_name,
            "current_tat_hours": round(self.current_tat_hours, 2) if self.current_tat_hours is not None else None,
            "threshold_hours": self.threshold_hours,
            "alert_level": self.alert_level,
            "alert_reason": self.alert_reason,
            "suggestion": self.suggestion,
            "is_spc_triggered": self.is_spc_triggered,
            "timestamp": self.timestamp,
        }


class AlertGenerator:
    """告警生成器"""

    # 告警级别阈值（小时）
    INFO_THRESHOLD_HOURS = 2.0   # 单环节超时 < 2h 为 info
    WARNING_THRESHOLD_HOURS = 8.0  # 单环节超时 2-8h 为 warning
    # 超过8h 或 SPC out_of_control 为 critical

    def __init__(self):
        pass

    def generate_alerts_from_tat(
        self,
        specimen_tat_results: List[dict],
        hospital_overrides: Optional[Dict] = None
    ) -> List[AlertEvent]:
        """
        从TAT计算结果生成告警

        Args:
            specimen_tat_results: TAT计算结果列表
            hospital_overrides: 医院特定配置

        Returns:
            List[AlertEvent]: 告警事件列表
        """
        alerts = []

        for specimen in specimen_tat_results:
            # 检查各环节状态
            for stage in specimen.get('stages', []):
                if stage['status'] == ThresholdLevel.OVERDUE.value:
                    elapsed = stage.get('elapsed_hours')
                    threshold = stage.get('threshold_overdue', stage.get('threshold_warning', 8.0))

                    # 判断告警级别
                    if elapsed is not None:
                        if elapsed < self.INFO_THRESHOLD_HOURS:
                            level = 'info'
                        elif elapsed < self.WARNING_THRESHOLD_HOURS:
                            level = 'warning'
                        else:
                            level = 'critical'
                    else:
                        level = 'critical'

                    # 生成告警原因描述
                    if elapsed is not None:
                        alert_reason = f"环节「{stage['stage_name']}」超时（{elapsed:.1f}h > {threshold:.1f}h）"
                    else:
                        alert_reason = f"环节「{stage['stage_name']}」缺失或无有效时间记录"

                    alert = AlertEvent(
                        specimen_id=specimen['specimen_id'],
                        hospital_id=specimen['hospital_id'],
                        hospital_name=specimen.get('hospital_name', ''),
                        dept=specimen.get('dept', '病理科'),
                        patient_id=specimen['patient_id'],
                        stage_code=stage['stage_code'],
                        stage_name=stage['stage_name'],
                        current_tat_hours=elapsed,
                        threshold_hours=threshold,
                        alert_level=level,
                        alert_reason=alert_reason,
                        suggestion=self._get_suggestion(stage['stage_code'], level),
                        is_spc_triggered=False,
                    )
                    alerts.append(alert)
                elif stage['status'] == ThresholdLevel.WARNING.value:
                    elapsed = stage.get('elapsed_hours')
                    threshold = stage.get('threshold_warning', 4.0)

                    alert = AlertEvent(
                        specimen_id=specimen['specimen_id'],
                        hospital_id=specimen['hospital_id'],
                        hospital_name=specimen.get('hospital_name', ''),
                        dept=specimen.get('dept', '病理科'),
                        patient_id=specimen['patient_id'],
                        stage_code=stage['stage_code'],
                        stage_name=stage['stage_name'],
                        current_tat_hours=elapsed,
                        threshold_hours=threshold,
                        alert_level='info',
                        alert_reason=f"环节「{stage['stage_name']}」接近超时（{elapsed:.1f}h > {threshold:.1f}h）",
                        suggestion=self._get_suggestion(stage['stage_code'], 'info'),
                        is_spc_triggered=False,
                    )
                    alerts.append(alert)

            # 检查总TAT是否超时
            total_tat = specimen.get('total_tat_hours')
            if total_tat is not None:
                if total_tat > 96.0:  # 超过96小时
                    alert = AlertEvent(
                        specimen_id=specimen['specimen_id'],
                        hospital_id=specimen['hospital_id'],
                        hospital_name=specimen.get('hospital_name', ''),
                        dept=specimen.get('dept', '病理科'),
                        patient_id=specimen['patient_id'],
                        stage_code='TOTAL',
                        stage_name='总TAT',
                        current_tat_hours=total_tat,
                        threshold_hours=96.0,
                        alert_level='critical',
                        alert_reason=f"标本总TAT严重超时（{total_tat:.1f}h > 96h）",
                        suggestion="立即检查病理标本流转各环节，确认标本位置和状态",
                        is_spc_triggered=False,
                    )
                    alerts.append(alert)

        return alerts

    def generate_alerts_from_spc(
        self,
        spc_results: List[SPCStageResult],
        specimens_by_hospital: Dict[str, List[dict]]
    ) -> List[AlertEvent]:
        """
        从SPC结果生成告警（SPC out_of_control触发）

        Args:
            spc_results: SPC计算结果列表
            specimens_by_hospital: 按医院分组的标本数据

        Returns:
            List[AlertEvent]: 告警事件列表
        """
        alerts = []

        for spc in spc_results:
            if spc.status == 'out_of_control':
                # SPC漂移，生成critical告警
                specimens = specimens_by_hospital.get(spc.hospital_id, [])
                recent_specimens = specimens[-10:] if specimens else []  # 最近10个

                alert = AlertEvent(
                    specimen_id='SPC-DRIFT',
                    hospital_id=spc.hospital_id,
                    hospital_name='',
                    dept='病理科',
                    patient_id='',
                    stage_code=spc.stage_code,
                    stage_name=spc.stage_name,
                    current_tat_hours=spc.ewma_value,
                    threshold_hours=spc.ucl if spc.ucl else spc.mean * 1.2,
                    alert_level='critical',
                    alert_reason=f"SPC控制图检测到「{spc.stage_name}」环节系统性漂移（EWMA={spc.ewma_value:.1f}超出UCL={spc.ucl:.1f}）",
                    suggestion=f"检查{spc.stage_name}环节的设备状态、人员排班和工作流程，确认是否存在系统性原因导致TAT升高",
                    is_spc_triggered=True,
                )
                alerts.append(alert)

        return alerts

    def generate_combined_alerts(
        self,
        specimen_tat_results: List[dict],
        spc_results: List[SPCStageResult],
        specimens_by_hospital: Dict[str, List[dict]],
        hospital_overrides: Optional[Dict] = None
    ) -> List[AlertEvent]:
        """
        综合TAT和SPC结果生成告警

        Args:
            specimen_tat_results: TAT计算结果
            spc_results: SPC计算结果
            specimens_by_hospital: 按医院分组的标本数据
            hospital_overrides: 医院特定配置

        Returns:
            List[AlertEvent]: 合并后的告警列表
        """
        # 收集所有告警
        all_alerts: List[AlertEvent] = []

        # 从TAT生成
        tat_alerts = self.generate_alerts_from_tat(specimen_tat_results, hospital_overrides)
        all_alerts.extend(tat_alerts)

        # 从SPC生成
        spc_alerts = self.generate_alerts_from_spc(spc_results, specimens_by_hospital)
        all_alerts.extend(spc_alerts)

        return all_alerts

    def _get_suggestion(self, stage_code: str, alert_level: str) -> str:
        """
        根据环节代码和告警级别获取建议

        Args:
            stage_code: 环节代码
            alert_level: 告警级别

        Returns:
            str: 建议文本
        """
        suggestions = {
            'COLLECTION': {
                'info': '检查取材医师是否在岗，取材室设备是否正常',
                'warning': '确认取材医师排班，检查是否有批量手术标本导致积压',
                'critical': '立即检查取材室状态，确认标本是否遗失或卡在取材前环节',
            },
            'FIXATION': {
                'info': '检查固定液是否充足，固定时间是否充足',
                'warning': '确认固定环节操作规范，检查是否有批量组织样本',
                'critical': '检查固定液补给记录，确认固定环节是否存在设备故障',
            },
            'DEHYDRATION': {
                'info': '检查脱水机运行状态，脱水试剂是否需要更换',
                'warning': '确认脱水机预约情况，检查是否有大批量组织同时处理',
                'critical': '立即检查脱水机故障日志，确认脱水机是否需要维修或试剂是否耗尽',
            },
            'EMBEDDING': {
                'info': '检查包埋机是否在用，包埋材料是否充足',
                'warning': '确认包埋工作人员排班，检查包埋队列积压情况',
                'critical': '检查包埋机和石蜡供给状态，确认是否存在设备故障',
            },
            'SECTIONING': {
                'info': '检查切片机状态，刀片是否需要更换',
                'warning': '确认切片技师排班，检查切片工作量是否过大',
                'critical': '立即检查切片机状态，确认是否存在设备故障导致积压',
            },
            'STAINING': {
                'info': '检查染色机运行状态，染色试剂是否充足',
                'warning': '确认染色流程是否规范，检查染色批次是否积压',
                'critical': '检查染色机和试剂供给状态，确认是否存在设备故障',
            },
            'REVIEWING': {
                'info': '检查病理医师阅片进度，确认阅片顺序是否合理',
                'warning': '确认病理医师工作负载，检查是否有大量报告积压',
                'critical': '立即检查病理医师排班和工作量，确认是否存在系统性延误',
            },
        }

        stage_suggestions = suggestions.get(stage_code, {
            'info': '检查该环节设备和人员状态',
            'warning': '确认该环节工作流程，排查积压原因',
            'critical': '立即检查该环节设备和人员状态，确认问题原因',
        })

        return stage_suggestions.get(alert_level, stage_suggestions['info'])