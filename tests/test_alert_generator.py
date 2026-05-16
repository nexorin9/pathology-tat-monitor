"""
测试用例：告警生成和CLI报告功能
验证告警生成和CLI报告的正确性
"""

import pytest
import sys
import os
from datetime import datetime
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.engine.alert_generator import AlertGenerator, AlertEvent
from src.engine.alert_prioritizer import AlertPrioritizer
from src.config.tat_thresholds import ThresholdLevel


class TestAlertGenerator:
    """测试 AlertGenerator 类"""

    def test_fixed_threshold_overdue_generates_alert(self):
        """固定阈值超时 → 生成告警（级别正确）"""
        gen = AlertGenerator()

        specimen_tat_results = [
            {
                'specimen_id': 'SP-001',
                'hospital_id': 'chenxing',
                'hospital_name': '晨星医院',
                'dept': '病理科',
                'patient_id': 'P001',
                'total_tat_hours': 33.0,
                'total_status': 'normal',
                'stages': [
                    {
                        'stage_code': 'COLLECTION',
                        'stage_name': '取材',
                        'elapsed_hours': 9.0,  # 超过8h overdue
                        'status': 'overdue',
                        'threshold_overdue': 8.0,
                        'threshold_warning': 6.0,
                    },
                    {
                        'stage_code': 'FIXATION',
                        'stage_name': '固定',
                        'elapsed_hours': 8.0,
                        'status': 'normal',
                        'threshold_overdue': 12.0,
                        'threshold_warning': 10.0,
                    }
                ]
            }
        ]

        alerts = gen.generate_alerts_from_tat(specimen_tat_results)

        # 应该生成1条告警（COLLECTION环节超时）
        assert len(alerts) == 1
        assert alerts[0].specimen_id == 'SP-001'
        assert alerts[0].stage_code == 'COLLECTION'
        assert alerts[0].alert_level == 'critical'  # 9.0h > 8h → critical
        assert '超时' in alerts[0].alert_reason

    def test_warning_threshold_generates_info_alert(self):
        """接近超时（warning级别）→ 生成info告警"""
        gen = AlertGenerator()

        specimen_tat_results = [
            {
                'specimen_id': 'SP-002',
                'hospital_id': 'chenxing',
                'hospital_name': '晨星医院',
                'dept': '病理科',
                'patient_id': 'P002',
                'total_tat_hours': 40.0,
                'total_status': 'normal',
                'stages': [
                    {
                        'stage_code': 'COLLECTION',
                        'stage_name': '取材',
                        'elapsed_hours': 6.5,  # 超过6h warning但小于8h overdue
                        'status': 'warning',
                        'threshold_overdue': 8.0,
                        'threshold_warning': 6.0,
                    }
                ]
            }
        ]

        alerts = gen.generate_alerts_from_tat(specimen_tat_results)

        assert len(alerts) == 1
        assert alerts[0].alert_level == 'info'
        assert '接近超时' in alerts[0].alert_reason

    def test_normal_data_no_alert(self):
        """正常数据 → 不生成告警"""
        gen = AlertGenerator()

        specimen_tat_results = [
            {
                'specimen_id': 'SP-003',
                'hospital_id': 'chenxing',
                'hospital_name': '晨星医院',
                'dept': '病理科',
                'patient_id': 'P003',
                'total_tat_hours': 30.0,
                'total_status': 'normal',
                'stages': [
                    {
                        'stage_code': 'COLLECTION',
                        'stage_name': '取材',
                        'elapsed_hours': 1.0,
                        'status': 'normal',
                        'threshold_overdue': 8.0,
                        'threshold_warning': 6.0,
                    },
                    {
                        'stage_code': 'FIXATION',
                        'stage_name': '固定',
                        'elapsed_hours': 4.0,
                        'status': 'normal',
                        'threshold_overdue': 12.0,
                        'threshold_warning': 10.0,
                    }
                ]
            }
        ]

        alerts = gen.generate_alerts_from_tat(specimen_tat_results)

        # 无告警（所有环节正常）
        assert len(alerts) == 0

    def test_total_tat_overdue_generates_critical_alert(self):
        """总TAT超过96小时 → 生成critical告警"""
        gen = AlertGenerator()

        specimen_tat_results = [
            {
                'specimen_id': 'SP-004',
                'hospital_id': 'chenxing',
                'hospital_name': '晨星医院',
                'dept': '病理科',
                'patient_id': 'P004',
                'total_tat_hours': 108.0,  # 超过96小时
                'total_status': 'overdue',
                'stages': []
            }
        ]

        alerts = gen.generate_alerts_from_tat(specimen_tat_results)

        # 应该有关于总TAT超时的告警
        total_alerts = [a for a in alerts if a.stage_code == 'TOTAL']
        assert len(total_alerts) == 1
        assert total_alerts[0].alert_level == 'critical'
        assert '总TAT严重超时' in total_alerts[0].alert_reason

    def test_spc_out_of_control_generates_alert(self):
        """SPC out_of_control → 生成告警"""
        from src.engine.spc_engine import SPCStageResult

        gen = AlertGenerator()

        spc_results = [
            SPCStageResult(
                hospital_id='chenxing',
                stage_code='DEHYDRATION',
                stage_name='脱水',
                mean=5.0,
                std=1.0,
                count=20,
                ewma_value=10.5,
                ucl=8.5,
                lcl=1.5,
                status='out_of_control'
            )
        ]

        specimens_by_hospital = {
            'chenxing': [
                {'specimen_id': 'SP-001', 'patient_id': 'P001'}
            ]
        }

        alerts = gen.generate_alerts_from_spc(spc_results, specimens_by_hospital)

        assert len(alerts) == 1
        assert alerts[0].alert_level == 'critical'
        assert alerts[0].is_spc_triggered is True
        assert '系统性漂移' in alerts[0].alert_reason


class TestAlertPrioritizer:
    """测试 AlertPrioritizer 类"""

    def test_alert_priority_ordering(self):
        """告警优先级排序正确"""
        prioritizer = AlertPrioritizer()

        alerts = [
            AlertEvent(
                specimen_id='SP-001',
                hospital_id='chenxing',
                hospital_name='晨星医院',
                dept='病理科',
                patient_id='P001',
                stage_code='COLLECTION',
                stage_name='取材',
                current_tat_hours=9.0,
                threshold_hours=8.0,
                alert_level='info',
                alert_reason='测试',
                suggestion='测试'
            ),
            AlertEvent(
                specimen_id='SP-002',
                hospital_id='chenxing',
                hospital_name='晨星医院',
                dept='病理科',
                patient_id='P002',
                stage_code='DEHYDRATION',
                stage_name='脱水',
                current_tat_hours=12.0,
                threshold_hours=8.0,
                alert_level='critical',
                alert_reason='测试',
                suggestion='测试'
            ),
            AlertEvent(
                specimen_id='SP-003',
                hospital_id='chenxing',
                hospital_name='晨星医院',
                dept='病理科',
                patient_id='P003',
                stage_code='FIXATION',
                stage_name='固定',
                current_tat_hours=7.0,
                threshold_hours=8.0,
                alert_level='warning',
                alert_reason='测试',
                suggestion='测试'
            ),
        ]

        sorted_alerts = prioritizer.prioritize(alerts, sort_by='level')

        # critical 应该排在最前面
        assert sorted_alerts[0].alert_level == 'critical'
        assert sorted_alerts[1].alert_level == 'warning'
        assert sorted_alerts[2].alert_level == 'info'

    def test_alert_summary_counts(self):
        """告警汇总统计正确"""
        prioritizer = AlertPrioritizer()

        alerts = [
            AlertEvent(
                specimen_id='SP-001', hospital_id='chenxing', hospital_name='晨星医院',
                dept='病理科', patient_id='P001', stage_code='COLLECTION', stage_name='取材',
                current_tat_hours=9.0, threshold_hours=8.0, alert_level='critical',
                alert_reason='测试', suggestion='测试'
            ),
            AlertEvent(
                specimen_id='SP-002', hospital_id='chenxing', hospital_name='晨星医院',
                dept='病理科', patient_id='P002', stage_code='DEHYDRATION', stage_name='脱水',
                current_tat_hours=12.0, threshold_hours=8.0, alert_level='critical',
                alert_reason='测试', suggestion='测试'
            ),
            AlertEvent(
                specimen_id='SP-003', hospital_id='chenxing', hospital_name='晨星医院',
                dept='病理科', patient_id='P003', stage_code='FIXATION', stage_name='固定',
                current_tat_hours=7.0, threshold_hours=8.0, alert_level='warning',
                alert_reason='测试', suggestion='测试'
            ),
            AlertEvent(
                specimen_id='SP-004', hospital_id='mingyue', hospital_name='明月医院',
                dept='病理科', patient_id='P004', stage_code='REVIEWING', stage_name='阅片',
                current_tat_hours=3.0, threshold_hours=8.0, alert_level='info',
                alert_reason='测试', suggestion='测试'
            ),
        ]

        summary = prioritizer.get_summary(alerts)

        assert summary['total'] == 4
        assert summary['critical'] == 2
        assert summary['warning'] == 1
        assert summary['info'] == 1

    def test_group_by_dept(self):
        """按科室分组正确"""
        prioritizer = AlertPrioritizer()

        alerts = [
            AlertEvent(
                specimen_id='SP-001', hospital_id='chenxing', hospital_name='晨星医院',
                dept='病理科', patient_id='P001', stage_code='COLLECTION', stage_name='取材',
                current_tat_hours=9.0, threshold_hours=8.0, alert_level='critical',
                alert_reason='测试', suggestion='测试'
            ),
            AlertEvent(
                specimen_id='SP-002', hospital_id='chenxing', hospital_name='晨星医院',
                dept='检验科', patient_id='P002', stage_code='DEHYDRATION', stage_name='脱水',
                current_tat_hours=12.0, threshold_hours=8.0, alert_level='critical',
                alert_reason='测试', suggestion='测试'
            ),
        ]

        dept_groups = prioritizer.group_by_dept(alerts)

        assert '病理科' in dept_groups
        assert '检验科' in dept_groups
        assert len(dept_groups['病理科']) == 1
        assert len(dept_groups['检验科']) == 1

    def test_group_by_stage(self):
        """按环节分组正确"""
        prioritizer = AlertPrioritizer()

        alerts = [
            AlertEvent(
                specimen_id='SP-001', hospital_id='chenxing', hospital_name='晨星医院',
                dept='病理科', patient_id='P001', stage_code='COLLECTION', stage_name='取材',
                current_tat_hours=9.0, threshold_hours=8.0, alert_level='critical',
                alert_reason='测试', suggestion='测试'
            ),
            AlertEvent(
                specimen_id='SP-002', hospital_id='chenxing', hospital_name='晨星医院',
                dept='病理科', patient_id='P002', stage_code='COLLECTION', stage_name='取材',
                current_tat_hours=10.0, threshold_hours=8.0, alert_level='critical',
                alert_reason='测试', suggestion='测试'
            ),
            AlertEvent(
                specimen_id='SP-003', hospital_id='chenxing', hospital_name='晨星医院',
                dept='病理科', patient_id='P003', stage_code='DEHYDRATION', stage_name='脱水',
                current_tat_hours=12.0, threshold_hours=8.0, alert_level='critical',
                alert_reason='测试', suggestion='测试'
            ),
        ]

        stage_groups = prioritizer.group_by_stage(alerts)

        assert 'COLLECTION' in stage_groups
        assert 'DEHYDRATION' in stage_groups
        assert len(stage_groups['COLLECTION']) == 2
        assert len(stage_groups['DEHYDRATION']) == 1


class TestAlertEvent:
    """测试 AlertEvent 数据类"""

    def test_to_dict(self):
        """告警事件转换为字典"""
        alert = AlertEvent(
            specimen_id='SP-001',
            hospital_id='chenxing',
            hospital_name='晨星医院',
            dept='病理科',
            patient_id='P001',
            stage_code='COLLECTION',
            stage_name='取材',
            current_tat_hours=9.5,
            threshold_hours=8.0,
            alert_level='critical',
            alert_reason='环节「取材」超时（9.5h > 8.0h）',
            suggestion='立即检查取材室状态',
            is_spc_triggered=False,
        )

        d = alert.to_dict()

        assert d['specimen_id'] == 'SP-001'
        assert d['hospital_id'] == 'chenxing'
        assert d['hospital_name'] == '晨星医院'
        assert d['stage_code'] == 'COLLECTION'
        assert d['current_tat_hours'] == 9.5
        assert d['threshold_hours'] == 8.0
        assert d['alert_level'] == 'critical'
        assert d['is_spc_triggered'] is False

    def test_to_dict_with_none_tat(self):
        """缺失时间戳时返回None"""
        alert = AlertEvent(
            specimen_id='SP-001',
            hospital_id='chenxing',
            hospital_name='晨星医院',
            dept='病理科',
            patient_id='P001',
            stage_code='DEHYDRATION',
            stage_name='脱水',
            current_tat_hours=None,
            threshold_hours=8.0,
            alert_level='critical',
            alert_reason='环节「脱水」缺失或无有效时间记录',
            suggestion='检查脱水机状态',
            is_spc_triggered=False,
        )

        d = alert.to_dict()

        assert d['current_tat_hours'] is None


if __name__ == '__main__':
    pytest.main([__file__, '-v'])