"""
测试用例：TAT计算引擎
验证TAT计算引擎的正确性
"""

import pytest
import sys
import os
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.engine.tat_calculator import (
    TATCalculator,
    StageTATResult,
    SpecimenTATResult,
    calculate_single_stage_elapsed
)
from src.engine.timeline_builder import (
    TimelineBuilder,
    SpecimenStage,
    SpecimenTimeline
)
from src.config.tat_thresholds import ThresholdLevel


class TestTATCalculator:
    """测试 TATCalculator 类"""

    def test_calculate_stage_tat_normal(self):
        """各环节耗时计算正确（elapsed_hours = end - start）"""
        calculator = TATCalculator()

        stage = SpecimenStage(
            stage_code='sampling',
            stage_name='取材',
            start_time=datetime(2026, 5, 15, 8, 0, 0),
            end_time=datetime(2026, 5, 15, 9, 0, 0),
            elapsed_hours=1.0
        )

        result = calculator.calculate_stage_tat(stage, 'chenxing')

        assert result.stage_code == 'sampling'
        assert result.elapsed_hours == 1.0
        assert result.status == ThresholdLevel.NORMAL

    def test_calculate_stage_tat_warning(self):
        """环节耗时超过warning阈值 → status为warning"""
        calculator = TATCalculator()

        # sampling默认阈值：warning=6h, overdue=8h
        # 6.5h > 6h (warning) 且 <= 8h (overdue) → WARNING
        stage = SpecimenStage(
            stage_code='sampling',
            stage_name='取材',
            start_time=datetime(2026, 5, 15, 8, 0, 0),
            end_time=datetime(2026, 5, 15, 14, 30, 0),  # 6.5小时
            elapsed_hours=6.5
        )

        result = calculator.calculate_stage_tat(stage, 'chenxing')

        assert result.status == ThresholdLevel.WARNING
        assert result.elapsed_hours == 6.5

    def test_calculate_stage_tat_overdue(self):
        """环节耗时超过overdue阈值 → status为overdue"""
        calculator = TATCalculator()

        stage = SpecimenStage(
            stage_code='sampling',
            stage_name='取材',
            start_time=datetime(2026, 5, 15, 8, 0, 0),
            end_time=datetime(2026, 5, 15, 17, 0, 0),  # 9小时
            elapsed_hours=9.0
        )

        result = calculator.calculate_stage_tat(stage, 'chenxing')

        assert result.status == ThresholdLevel.OVERDUE

    def test_calculate_stage_tat_missing(self):
        """缺失环节 → is_missing=True, status为overdue"""
        calculator = TATCalculator()

        stage = SpecimenStage(
            stage_code='dehydration',
            stage_name='脱水',
            start_time=None,
            end_time=None,
            elapsed_hours=None
        )

        result = calculator.calculate_stage_tat(stage, 'chenxing')

        assert result.is_missing is True
        assert result.status == ThresholdLevel.OVERDUE

    def test_calculate_specimen_tat_normal(self):
        """正常标本总TAT计算正确"""
        builder = TimelineBuilder()
        specimen_record = {
            'specimen_id': 'SP-001',
            'hospital_id': 'chenxing',
            'patient_id': 'P001',
            'order_id': 'ORD001',
            'pathology_stages': [
                {'stage_code': 'COLLECTION', 'stage_name': '取材', 'start_time': '2026-05-15T08:00:00', 'end_time': '2026-05-15T09:00:00', 'elapsed_hours': 1.0},
                {'stage_code': 'FIXATION', 'stage_name': '固定', 'start_time': '2026-05-15T09:00:00', 'end_time': '2026-05-15T17:00:00', 'elapsed_hours': 8.0},
                {'stage_code': 'DEHYDRATION', 'stage_name': '脱水', 'start_time': '2026-05-15T17:00:00', 'end_time': '2026-05-15T21:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'EMBEDDING', 'stage_name': '包埋', 'start_time': '2026-05-15T21:00:00', 'end_time': '2026-05-16T01:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'SECTIONING', 'stage_name': '切片', 'start_time': '2026-05-16T01:00:00', 'end_time': '2026-05-16T05:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'STAINING', 'stage_name': '染色', 'start_time': '2026-05-16T05:00:00', 'end_time': '2026-05-16T13:00:00', 'elapsed_hours': 8.0},
                {'stage_code': 'REVIEWING', 'stage_name': '阅片', 'start_time': '2026-05-16T13:00:00', 'end_time': '2026-05-16T17:00:00', 'elapsed_hours': 4.0},
            ]
        }

        timeline = builder.build(specimen_record)
        calculator = TATCalculator()

        result = calculator.calculate_specimen_tat(timeline, 'chenxing')

        # 总TAT = 17:00 - 08:00 = 33小时
        assert result.total_tat_hours == 33.0
        assert result.total_status == ThresholdLevel.NORMAL
        assert len(result.stage_results) == 7

    def test_calculate_specimen_tat_overdue(self):
        """总TAT超过96小时 → overdue"""
        builder = TimelineBuilder()
        specimen_record = {
            'specimen_id': 'SP-002',
            'hospital_id': 'chenxing',
            'patient_id': 'P002',
            'order_id': 'ORD002',
            'pathology_stages': [
                # 总TAT需要超过96小时（4天）
                # 从5月10日08:00 到 5月14日20:00 = 108小时
                {'stage_code': 'COLLECTION', 'stage_name': '取材', 'start_time': '2026-05-10T08:00:00', 'end_time': '2026-05-10T09:00:00', 'elapsed_hours': 1.0},
                {'stage_code': 'FIXATION', 'stage_name': '固定', 'start_time': '2026-05-10T09:00:00', 'end_time': '2026-05-10T17:00:00', 'elapsed_hours': 8.0},
                {'stage_code': 'DEHYDRATION', 'stage_name': '脱水', 'start_time': '2026-05-10T17:00:00', 'end_time': '2026-05-11T21:00:00', 'elapsed_hours': 28.0},  # 28小时超时
                {'stage_code': 'EMBEDDING', 'stage_name': '包埋', 'start_time': '2026-05-11T21:00:00', 'end_time': '2026-05-12T05:00:00', 'elapsed_hours': 8.0},
                {'stage_code': 'SECTIONING', 'stage_name': '切片', 'start_time': '2026-05-12T05:00:00', 'end_time': '2026-05-12T13:00:00', 'elapsed_hours': 8.0},
                {'stage_code': 'STAINING', 'stage_name': '染色', 'start_time': '2026-05-12T13:00:00', 'end_time': '2026-05-13T05:00:00', 'elapsed_hours': 16.0},
                {'stage_code': 'REVIEWING', 'stage_name': '阅片', 'start_time': '2026-05-13T05:00:00', 'end_time': '2026-05-14T20:00:00', 'elapsed_hours': 39.0},  # 39小时超时
            ]
        }

        timeline = builder.build(specimen_record)
        calculator = TATCalculator()

        result = calculator.calculate_specimen_tat(timeline, 'chenxing')

        # 总TAT = 14日20:00 - 10日08:00 = 108小时 (>96)
        assert result.total_tat_hours > 96.0
        assert result.total_status == ThresholdLevel.OVERDUE

    def test_calculate_batch(self):
        """批量计算TAT"""
        builder = TimelineBuilder()
        records = [
            {
                'specimen_id': 'SP-001',
                'hospital_id': 'chenxing',
                'patient_id': 'P001',
                'order_id': 'ORD001',
                'pathology_stages': [
                    {'stage_code': 'COLLECTION', 'stage_name': '取材', 'start_time': '2026-05-15T08:00:00', 'end_time': '2026-05-15T09:00:00', 'elapsed_hours': 1.0},
                    {'stage_code': 'FIXATION', 'stage_name': '固定', 'start_time': '2026-05-15T09:00:00', 'end_time': '2026-05-15T17:00:00', 'elapsed_hours': 8.0},
                    {'stage_code': 'DEHYDRATION', 'stage_name': '脱水', 'start_time': '2026-05-15T17:00:00', 'end_time': '2026-05-15T21:00:00', 'elapsed_hours': 4.0},
                    {'stage_code': 'EMBEDDING', 'stage_name': '包埋', 'start_time': '2026-05-15T21:00:00', 'end_time': '2026-05-16T01:00:00', 'elapsed_hours': 4.0},
                    {'stage_code': 'SECTIONING', 'stage_name': '切片', 'start_time': '2026-05-16T01:00:00', 'end_time': '2026-05-16T05:00:00', 'elapsed_hours': 4.0},
                    {'stage_code': 'STAINING', 'stage_name': '染色', 'start_time': '2026-05-16T05:00:00', 'end_time': '2026-05-16T13:00:00', 'elapsed_hours': 8.0},
                    {'stage_code': 'REVIEWING', 'stage_name': '阅片', 'start_time': '2026-05-16T13:00:00', 'end_time': '2026-05-16T17:00:00', 'elapsed_hours': 4.0},
                ]
            },
            {
                'specimen_id': 'SP-002',
                'hospital_id': 'chenxing',
                'patient_id': 'P002',
                'order_id': 'ORD002',
                'pathology_stages': [
                    {'stage_code': 'COLLECTION', 'stage_name': '取材', 'start_time': '2026-05-15T08:00:00', 'end_time': '2026-05-15T09:00:00', 'elapsed_hours': 1.0},
                    {'stage_code': 'FIXATION', 'stage_name': '固定', 'start_time': '2026-05-15T09:00:00', 'end_time': '2026-05-15T17:00:00', 'elapsed_hours': 8.0},
                    {'stage_code': 'DEHYDRATION', 'stage_name': '脱水', 'start_time': '2026-05-15T17:00:00', 'end_time': '2026-05-15T21:00:00', 'elapsed_hours': 4.0},
                    {'stage_code': 'EMBEDDING', 'stage_name': '包埋', 'start_time': '2026-05-15T21:00:00', 'end_time': '2026-05-16T01:00:00', 'elapsed_hours': 4.0},
                    {'stage_code': 'SECTIONING', 'stage_name': '切片', 'start_time': '2026-05-16T01:00:00', 'end_time': '2026-05-16T05:00:00', 'elapsed_hours': 4.0},
                    {'stage_code': 'STAINING', 'stage_name': '染色', 'start_time': '2026-05-16T05:00:00', 'end_time': '2026-05-16T13:00:00', 'elapsed_hours': 8.0},
                    {'stage_code': 'REVIEWING', 'stage_name': '阅片', 'start_time': '2026-05-16T13:00:00', 'end_time': '2026-05-16T17:00:00', 'elapsed_hours': 4.0},
                ]
            }
        ]

        timelines = builder.build_batch(records)
        calculator = TATCalculator()

        results = calculator.calculate_batch(timelines, 'chenxing')

        assert len(results) == 2
        assert results[0].specimen_id == 'SP-001'
        assert results[1].specimen_id == 'SP-002'
        assert results[0].total_tat_hours == 33.0
        assert results[1].total_tat_hours == 33.0

    def test_calculate_cumulative_tat(self):
        """计算累计TAT"""
        builder = TimelineBuilder()
        specimen_record = {
            'specimen_id': 'SP-001',
            'hospital_id': 'chenxing',
            'patient_id': 'P001',
            'order_id': 'ORD001',
            'pathology_stages': [
                {'stage_code': 'COLLECTION', 'stage_name': '取材', 'start_time': '2026-05-15T08:00:00', 'end_time': '2026-05-15T09:00:00', 'elapsed_hours': 1.0},
                {'stage_code': 'FIXATION', 'stage_name': '固定', 'start_time': '2026-05-15T09:00:00', 'end_time': '2026-05-15T17:00:00', 'elapsed_hours': 8.0},
                {'stage_code': 'DEHYDRATION', 'stage_name': '脱水', 'start_time': '2026-05-15T17:00:00', 'end_time': '2026-05-15T21:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'EMBEDDING', 'stage_name': '包埋', 'start_time': '2026-05-15T21:00:00', 'end_time': '2026-05-16T01:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'SECTIONING', 'stage_name': '切片', 'start_time': '2026-05-16T01:00:00', 'end_time': '2026-05-16T05:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'STAINING', 'stage_name': '染色', 'start_time': '2026-05-16T05:00:00', 'end_time': '2026-05-16T13:00:00', 'elapsed_hours': 8.0},
                {'stage_code': 'REVIEWING', 'stage_name': '阅片', 'start_time': '2026-05-16T13:00:00', 'end_time': '2026-05-16T17:00:00', 'elapsed_hours': 4.0},
            ]
        }

        timeline = builder.build(specimen_record)
        calculator = TATCalculator()

        result = calculator.calculate_specimen_tat(timeline, 'chenxing')

        # cumulative_tat: 每个环节相对于取材开始的时间
        assert result.cumulative_tat_hours is not None
        assert 'sampling' in result.cumulative_tat_hours
        assert 'reading' in result.cumulative_tat_hours
        # reading应该在33小时左右（取材9点结束 -> 第二天17点结束 = 32小时从开始）
        assert result.cumulative_tat_hours['reading'] > 30

    def test_threshold_comparison(self):
        """阈值对比（正常/警告/超时）判断正确"""
        calculator = TATCalculator()

        # sampling环节 threshold: warning=6h, overdue=8h (从pathology_stages.py)
        stage = SpecimenStage(
            stage_code='sampling',
            stage_name='取材',
            start_time=datetime(2026, 5, 15, 8, 0, 0),
            end_time=datetime(2026, 5, 15, 13, 0, 0),
            elapsed_hours=5.0
        )

        result = calculator.calculate_stage_tat(stage, 'chenxing')

        # 5小时 < 6小时（warning阈值）→ normal
        assert result.status == ThresholdLevel.NORMAL


class TestCalculateSingleStageElapsed:
    """测试辅助函数 calculate_single_stage_elapsed"""

    def test_calculate_with_complete_times(self):
        """有时间戳时计算elapsed_hours"""
        stage = SpecimenStage(
            stage_code='sampling',
            stage_name='取材',
            start_time=datetime(2026, 5, 15, 8, 0, 0),
            end_time=datetime(2026, 5, 15, 10, 0, 0)
        )

        elapsed = calculate_single_stage_elapsed(stage)
        assert elapsed == 2.0

    def test_calculate_with_missing_times(self):
        """缺少时间戳时返回None"""
        stage = SpecimenStage(
            stage_code='sampling',
            stage_name='取材',
            start_time=None,
            end_time=None
        )

        elapsed = calculate_single_stage_elapsed(stage)
        assert elapsed is None


if __name__ == '__main__':
    pytest.main([__file__, '-v'])