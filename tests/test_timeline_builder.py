"""
测试用例：时序对齐引擎
验证时序对齐引擎的正确性：正常标本、缺失环节、时间倒流等边界情况
"""

import pytest
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.engine.timeline_builder import (
    TimelineBuilder,
    SpecimenStage,
    SpecimenTimeline,
    STAGE_ORDER
)
from src.engine.alignment_validator import AlignmentValidator, get_timeline_statistics


class TestSpecimenStage:
    """测试 SpecimenStage 类"""

    def test_is_missing_when_no_times(self):
        """空时间戳 → 判定为缺失环节"""
        stage = SpecimenStage(stage_code='sampling', stage_name='取材')
        assert stage.is_missing() is True

    def test_is_not_missing_when_has_times(self):
        """有任一时间戳 → 不是缺失"""
        from datetime import datetime
        stage = SpecimenStage(
            stage_code='sampling',
            stage_name='取材',
            start_time=datetime(2026, 5, 15, 8, 0, 0),
            end_time=datetime(2026, 5, 15, 9, 0, 0)
        )
        assert stage.is_missing() is False

    def test_has_time_reversal_normal(self):
        """正常时序：后环节开始时间晚于前环节结束 → 无时间倒流"""
        from datetime import datetime
        current = SpecimenStage(
            stage_code='sampling',
            stage_name='取材',
            start_time=datetime(2026, 5, 15, 8, 0, 0),
            end_time=datetime(2026, 5, 15, 9, 0, 0)
        )
        next_stage = SpecimenStage(
            stage_code='fixation',
            stage_name='固定',
            start_time=datetime(2026, 5, 15, 10, 0, 0),
            end_time=datetime(2026, 5, 15, 18, 0, 0)
        )
        assert current.has_time_reversal(next_stage) is False

    def test_has_time_reversal_reversed(self):
        """时间倒流：后环节开始时间早于前环节结束 → 检测到时间倒流"""
        from datetime import datetime
        current = SpecimenStage(
            stage_code='sampling',
            stage_name='取材',
            start_time=datetime(2026, 5, 15, 8, 0, 0),
            end_time=datetime(2026, 5, 15, 9, 0, 0)
        )
        next_stage = SpecimenStage(
            stage_code='fixation',
            stage_name='固定',
            start_time=datetime(2026, 5, 15, 8, 30, 0),  # 早于取材结束时间
            end_time=datetime(2026, 5, 15, 18, 0, 0)
        )
        assert current.has_time_reversal(next_stage) is True


class TestSpecimenTimeline:
    """测试 SpecimenTimeline 类"""

    def test_get_stage_found(self):
        """获取存在的环节"""
        stage = SpecimenStage(stage_code='sampling', stage_name='取材')
        timeline = SpecimenTimeline(
            specimen_id='SP-001',
            hospital_id='chenxing',
            patient_id='P001',
            order_id='ORD001',
            stages=[stage]
        )
        found = timeline.get_stage('sampling')
        assert found is not None
        assert found.stage_code == 'sampling'

    def test_get_stage_not_found(self):
        """获取不存在的环节"""
        timeline = SpecimenTimeline(
            specimen_id='SP-001',
            hospital_id='chenxing',
            patient_id='P001',
            order_id='ORD001',
            stages=[]
        )
        found = timeline.get_stage('sampling')
        assert found is None

    def test_get_total_tat_hours_normal(self):
        """计算总TAT：正常情况"""
        from datetime import datetime
        stages = [
            SpecimenStage(
                stage_code='sampling',
                stage_name='取材',
                start_time=datetime(2026, 5, 15, 8, 0, 0),
                end_time=datetime(2026, 5, 15, 9, 0, 0)
            ),
            SpecimenStage(
                stage_code='reading',
                stage_name='阅片',
                start_time=datetime(2026, 5, 15, 10, 0, 0),
                end_time=datetime(2026, 5, 16, 8, 0, 0)  # 24小时
            )
        ]
        timeline = SpecimenTimeline(
            specimen_id='SP-001',
            hospital_id='chenxing',
            patient_id='P001',
            order_id='ORD001',
            stages=stages
        )
        total = timeline.get_total_tat_hours()
        assert total == 24.0

    def test_get_total_tat_hours_missing_start(self):
        """计算总TAT：缺少开始时间 → 返回 None"""
        from datetime import datetime
        stages = [
            SpecimenStage(
                stage_code='sampling',
                stage_name='取材',
                start_time=None,
                end_time=datetime(2026, 5, 15, 9, 0, 0)
            ),
            SpecimenStage(
                stage_code='reading',
                stage_name='阅片',
                start_time=datetime(2026, 5, 15, 10, 0, 0),
                end_time=datetime(2026, 5, 16, 8, 0, 0)
            )
        ]
        timeline = SpecimenTimeline(
            specimen_id='SP-001',
            hospital_id='chenxing',
            patient_id='P001',
            order_id='ORD001',
            stages=stages
        )
        total = timeline.get_total_tat_hours()
        assert total is None

    def test_get_overdue_stages(self):
        """获取超时环节列表"""
        from datetime import datetime
        stages = [
            SpecimenStage(
                stage_code='sampling',
                stage_name='取材',
                start_time=datetime(2026, 5, 15, 8, 0, 0),
                end_time=datetime(2026, 5, 15, 12, 0, 0),  # 4小时
                elapsed_hours=4.0
            ),
            SpecimenStage(
                stage_code='fixation',
                stage_name='固定',
                start_time=datetime(2026, 5, 15, 12, 0, 0),
                end_time=datetime(2026, 5, 15, 22, 0, 0),  # 10小时
                elapsed_hours=10.0  # 超时（阈值 warning=9, overdue=12）
            )
        ]
        timeline = SpecimenTimeline(
            specimen_id='SP-001',
            hospital_id='chenxing',
            patient_id='P001',
            order_id='ORD001',
            stages=stages
        )
        thresholds = {'sampling': 8.0, 'fixation': 12.0}
        overdue = timeline.get_overdue_stages(thresholds)
        assert len(overdue) == 0  # 4 < 8, 10 < 12

        thresholds = {'sampling': 8.0, 'fixation': 8.0}  # 更严格的阈值
        overdue = timeline.get_overdue_stages(thresholds)
        assert len(overdue) == 1
        assert overdue[0].stage_code == 'fixation'


class TestTimelineBuilder:
    """测试 TimelineBuilder 类"""

    def test_build_normal_specimen(self):
        """正常7环节标本 → 时序对齐成功"""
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

        assert timeline.specimen_id == 'SP-001'
        assert len(timeline.stages) == 7
        assert len(timeline.missing_stages) == 0
        assert len(timeline.time_reversals) == 0
        assert timeline.is_valid is True
        # 验证环节顺序
        assert timeline.stages[0].stage_code == 'sampling'
        assert timeline.stages[6].stage_code == 'reading'

    def test_build_missing_one_stage(self):
        """缺失1个环节 → 报告缺失环节名称"""
        builder = TimelineBuilder()
        specimen_record = {
            'specimen_id': 'SP-002',
            'hospital_id': 'chenxing',
            'patient_id': 'P002',
            'order_id': 'ORD002',
            'pathology_stages': [
                {'stage_code': 'COLLECTION', 'stage_name': '取材', 'start_time': '2026-05-15T08:00:00', 'end_time': '2026-05-15T09:00:00', 'elapsed_hours': 1.0},
                {'stage_code': 'FIXATION', 'stage_name': '固定', 'start_time': '2026-05-15T09:00:00', 'end_time': '2026-05-15T17:00:00', 'elapsed_hours': 8.0},
                # 缺失 DEHYDRATION
                {'stage_code': 'EMBEDDING', 'stage_name': '包埋', 'start_time': '2026-05-15T21:00:00', 'end_time': '2026-05-16T01:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'SECTIONING', 'stage_name': '切片', 'start_time': '2026-05-16T01:00:00', 'end_time': '2026-05-16T05:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'STAINING', 'stage_name': '染色', 'start_time': '2026-05-16T05:00:00', 'end_time': '2026-05-16T13:00:00', 'elapsed_hours': 8.0},
                {'stage_code': 'REVIEWING', 'stage_name': '阅片', 'start_time': '2026-05-16T13:00:00', 'end_time': '2026-05-16T17:00:00', 'elapsed_hours': 4.0},
            ]
        }

        timeline = builder.build(specimen_record)

        assert len(timeline.stages) == 7  # 仍然有7个环节，但缺失的为null
        assert 'dehydration' in timeline.missing_stages
        assert timeline.is_valid is True  # 缺失环节不算invalid，只算warning

    def test_build_time_reversal(self):
        """时间倒流（阅片时间早于染色） → 报告时序矛盾"""
        builder = TimelineBuilder()
        specimen_record = {
            'specimen_id': 'SP-003',
            'hospital_id': 'chenxing',
            'patient_id': 'P003',
            'order_id': 'ORD003',
            'pathology_stages': [
                {'stage_code': 'COLLECTION', 'stage_name': '取材', 'start_time': '2026-05-15T08:00:00', 'end_time': '2026-05-15T09:00:00', 'elapsed_hours': 1.0},
                {'stage_code': 'FIXATION', 'stage_name': '固定', 'start_time': '2026-05-15T09:00:00', 'end_time': '2026-05-15T17:00:00', 'elapsed_hours': 8.0},
                {'stage_code': 'DEHYDRATION', 'stage_name': '脱水', 'start_time': '2026-05-15T17:00:00', 'end_time': '2026-05-15T21:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'EMBEDDING', 'stage_name': '包埋', 'start_time': '2026-05-15T21:00:00', 'end_time': '2026-05-16T01:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'SECTIONING', 'stage_name': '切片', 'start_time': '2026-05-16T01:00:00', 'end_time': '2026-05-16T05:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'STAINING', 'stage_name': '染色', 'start_time': '2026-05-16T08:00:00', 'end_time': '2026-05-16T13:00:00', 'elapsed_hours': 5.0},  # 5点结束
                {'stage_code': 'REVIEWING', 'stage_name': '阅片', 'start_time': '2026-05-16T04:00:00', 'end_time': '2026-05-16T17:00:00', 'elapsed_hours': 13.0},  # 4点开始，早于染色结束
            ]
        }

        timeline = builder.build(specimen_record)

        assert len(timeline.time_reversals) >= 1
        assert timeline.is_valid is False
        # 找到染色到阅片的倒流
        reversal_found = False
        for reversal in timeline.time_reversals:
            if reversal['from_stage'] == 'staining' and reversal['to_stage'] == 'reading':
                reversal_found = True
                break
        assert reversal_found is True

    def test_build_empty_timestamps(self):
        """空时间戳 → 环节存在但时间为None，不算缺失（missing_stages指完全缺席）"""
        builder = TimelineBuilder()
        specimen_record = {
            'specimen_id': 'SP-004',
            'hospital_id': 'chenxing',
            'patient_id': 'P004',
            'order_id': 'ORD004',
            'pathology_stages': [
                # sampling: 只有 start_time，没有 end_time → 不是 missing，但 elapsed 为 None
                {'stage_code': 'COLLECTION', 'stage_name': '取材', 'start_time': '2026-05-15T08:00:00', 'end_time': None, 'elapsed_hours': None},
                # fixation: 两个时间戳都是 None → 环节存在但时间为 None（不算 missing_stages）
                {'stage_code': 'FIXATION', 'stage_name': '固定', 'start_time': None, 'end_time': None, 'elapsed_hours': None},
                {'stage_code': 'DEHYDRATION', 'stage_name': '脱水', 'start_time': '2026-05-15T17:00:00', 'end_time': '2026-05-15T21:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'EMBEDDING', 'stage_name': '包埋', 'start_time': '2026-05-15T21:00:00', 'end_time': '2026-05-16T01:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'SECTIONING', 'stage_name': '切片', 'start_time': '2026-05-16T01:00:00', 'end_time': '2026-05-16T05:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'STAINING', 'stage_name': '染色', 'start_time': '2026-05-16T05:00:00', 'end_time': '2026-05-16T13:00:00', 'elapsed_hours': 8.0},
                {'stage_code': 'REVIEWING', 'stage_name': '阅片', 'start_time': '2026-05-16T13:00:00', 'end_time': '2026-05-16T17:00:00', 'elapsed_hours': 4.0},
            ]
        }

        timeline = builder.build(specimen_record)

        # FIXATION 两个时间戳都是 None，但 stage 存在于输入数据中 → 不在 missing_stages 中
        # (missing_stages 仅记录完全缺席的环节)
        assert 'fixation' not in timeline.missing_stages
        # 验证 fixation 环节的 start_time 和 end_time 都是 None
        fixation_stage = timeline.get_stage('fixation')
        assert fixation_stage is not None
        assert fixation_stage.start_time is None
        assert fixation_stage.end_time is None
        assert fixation_stage.is_missing() is True  # is_missing() 检查 start_time 和 end_time 都为 None

        # SAMPLING 有 start_time 但无 end_time → elapsed_hours 为 None
        sampling_stage = timeline.get_stage('sampling')
        assert sampling_stage is not None
        assert sampling_stage.start_time is not None
        assert sampling_stage.end_time is None
        assert sampling_stage.elapsed_hours is None
        assert sampling_stage.is_missing() is False  # 有 start_time 所以不是 missing

    def test_build_batch(self):
        """批量构建时间线"""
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

        assert len(timelines) == 2
        assert timelines[0].specimen_id == 'SP-001'
        assert timelines[1].specimen_id == 'SP-002'

    def test_parse_datetime_various_formats(self):
        """测试多种时间格式解析"""
        builder = TimelineBuilder()

        # 测试 ISO 格式（带毫秒）
        dt = builder._parse_datetime('2026-05-15T08:00:00.123456')
        assert dt is not None
        assert dt.year == 2026
        assert dt.month == 5
        assert dt.day == 15

        # 测试 ISO 格式（不带毫秒）
        dt = builder._parse_datetime('2026-05-15T08:00:00')
        assert dt is not None

        # 测试 普通格式
        dt = builder._parse_datetime('2026-05-15 08:00:00')
        assert dt is not None

        # 测试 短格式
        dt = builder._parse_datetime('2026-05-15')
        assert dt is not None

        # 测试 无效格式
        dt = builder._parse_datetime('invalid-date')
        assert dt is None


class TestAlignmentValidator:
    """测试 AlignmentValidator 类"""

    def test_validate_normal_timeline(self):
        """正常时间线 → 验证通过"""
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

        validator = AlignmentValidator(require_all_stages=False)
        result = validator.validate(timeline)

        assert result['is_valid'] is True
        assert len(result['errors']) == 0

    def test_validate_missing_stages_warning(self):
        """缺失环节（非必须）→ 只产生 warning"""
        builder = TimelineBuilder()
        specimen_record = {
            'specimen_id': 'SP-002',
            'hospital_id': 'chenxing',
            'patient_id': 'P002',
            'order_id': 'ORD002',
            'pathology_stages': [
                {'stage_code': 'COLLECTION', 'stage_name': '取材', 'start_time': '2026-05-15T08:00:00', 'end_time': '2026-05-15T09:00:00', 'elapsed_hours': 1.0},
                # 缺失 FIXATION
                {'stage_code': 'DEHYDRATION', 'stage_name': '脱水', 'start_time': '2026-05-15T17:00:00', 'end_time': '2026-05-15T21:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'EMBEDDING', 'stage_name': '包埋', 'start_time': '2026-05-15T21:00:00', 'end_time': '2026-05-16T01:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'SECTIONING', 'stage_name': '切片', 'start_time': '2026-05-16T01:00:00', 'end_time': '2026-05-16T05:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'STAINING', 'stage_name': '染色', 'start_time': '2026-05-16T05:00:00', 'end_time': '2026-05-16T13:00:00', 'elapsed_hours': 8.0},
                {'stage_code': 'REVIEWING', 'stage_name': '阅片', 'start_time': '2026-05-16T13:00:00', 'end_time': '2026-05-16T17:00:00', 'elapsed_hours': 4.0},
            ]
        }
        timeline = builder.build(specimen_record)

        validator = AlignmentValidator(require_all_stages=False)
        result = validator.validate(timeline)

        # 非必须模式，缺失环节只产生 warning
        assert result['is_valid'] is True
        assert len(result['warnings']) >= 1

    def test_validate_missing_stages_error(self):
        """缺失环节（必须）→ 产生 error"""
        builder = TimelineBuilder()
        specimen_record = {
            'specimen_id': 'SP-003',
            'hospital_id': 'chenxing',
            'patient_id': 'P003',
            'order_id': 'ORD003',
            'pathology_stages': [
                {'stage_code': 'COLLECTION', 'stage_name': '取材', 'start_time': '2026-05-15T08:00:00', 'end_time': '2026-05-15T09:00:00', 'elapsed_hours': 1.0},
                # 缺失 FIXATION
                {'stage_code': 'DEHYDRATION', 'stage_name': '脱水', 'start_time': '2026-05-15T17:00:00', 'end_time': '2026-05-15T21:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'EMBEDDING', 'stage_name': '包埋', 'start_time': '2026-05-15T21:00:00', 'end_time': '2026-05-16T01:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'SECTIONING', 'stage_name': '切片', 'start_time': '2026-05-16T01:00:00', 'end_time': '2026-05-16T05:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'STAINING', 'stage_name': '染色', 'start_time': '2026-05-16T05:00:00', 'end_time': '2026-05-16T13:00:00', 'elapsed_hours': 8.0},
                {'stage_code': 'REVIEWING', 'stage_name': '阅片', 'start_time': '2026-05-16T13:00:00', 'end_time': '2026-05-16T17:00:00', 'elapsed_hours': 4.0},
            ]
        }
        timeline = builder.build(specimen_record)

        validator = AlignmentValidator(require_all_stages=True)
        result = validator.validate(timeline)

        # 必须模式，缺失环节产生 error
        assert result['is_valid'] is False
        assert len(result['errors']) >= 1

    def test_validate_time_reversal(self):
        """时间倒流 → 验证失败，产生 error"""
        builder = TimelineBuilder()
        specimen_record = {
            'specimen_id': 'SP-004',
            'hospital_id': 'chenxing',
            'patient_id': 'P004',
            'order_id': 'ORD004',
            'pathology_stages': [
                {'stage_code': 'COLLECTION', 'stage_name': '取材', 'start_time': '2026-05-15T08:00:00', 'end_time': '2026-05-15T09:00:00', 'elapsed_hours': 1.0},
                {'stage_code': 'FIXATION', 'stage_name': '固定', 'start_time': '2026-05-15T09:00:00', 'end_time': '2026-05-15T17:00:00', 'elapsed_hours': 8.0},
                {'stage_code': 'DEHYDRATION', 'stage_name': '脱水', 'start_time': '2026-05-15T17:00:00', 'end_time': '2026-05-15T21:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'EMBEDDING', 'stage_name': '包埋', 'start_time': '2026-05-15T21:00:00', 'end_time': '2026-05-16T01:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'SECTIONING', 'stage_name': '切片', 'start_time': '2026-05-16T01:00:00', 'end_time': '2026-05-16T05:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'STAINING', 'stage_name': '染色', 'start_time': '2026-05-16T08:00:00', 'end_time': '2026-05-16T13:00:00', 'elapsed_hours': 5.0},
                {'stage_code': 'REVIEWING', 'stage_name': '阅片', 'start_time': '2026-05-16T04:00:00', 'end_time': '2026-05-16T17:00:00', 'elapsed_hours': 13.0},
            ]
        }
        timeline = builder.build(specimen_record)

        validator = AlignmentValidator(require_all_stages=False)
        result = validator.validate(timeline)

        assert result['is_valid'] is False
        assert len(result['errors']) >= 1

    def test_validate_missing_start(self):
        """缺少取材开始时间 → 验证失败"""
        builder = TimelineBuilder()
        specimen_record = {
            'specimen_id': 'SP-005',
            'hospital_id': 'chenxing',
            'patient_id': 'P005',
            'order_id': 'ORD005',
            'pathology_stages': [
                {'stage_code': 'COLLECTION', 'stage_name': '取材', 'start_time': None, 'end_time': '2026-05-15T09:00:00', 'elapsed_hours': 1.0},
                {'stage_code': 'FIXATION', 'stage_name': '固定', 'start_time': '2026-05-15T09:00:00', 'end_time': '2026-05-15T17:00:00', 'elapsed_hours': 8.0},
                {'stage_code': 'DEHYDRATION', 'stage_name': '脱水', 'start_time': '2026-05-15T17:00:00', 'end_time': '2026-05-15T21:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'EMBEDDING', 'stage_name': '包埋', 'start_time': '2026-05-15T21:00:00', 'end_time': '2026-05-16T01:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'SECTIONING', 'stage_name': '切片', 'start_time': '2026-05-16T01:00:00', 'end_time': '2026-05-16T05:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'STAINING', 'stage_name': '染色', 'start_time': '2026-05-16T05:00:00', 'end_time': '2026-05-16T13:00:00', 'elapsed_hours': 8.0},
                {'stage_code': 'REVIEWING', 'stage_name': '阅片', 'start_time': '2026-05-16T13:00:00', 'end_time': '2026-05-16T17:00:00', 'elapsed_hours': 4.0},
            ]
        }
        timeline = builder.build(specimen_record)

        validator = AlignmentValidator(require_all_stages=False)
        result = validator.validate(timeline)

        assert result['is_valid'] is False

    def test_validate_batch(self):
        """批量验证"""
        builder = TimelineBuilder()
        validator = AlignmentValidator(require_all_stages=False)

        # 正常标本
        normal_record = {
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

        # 缺失环节的标本
        missing_record = {
            'specimen_id': 'SP-002',
            'hospital_id': 'chenxing',
            'patient_id': 'P002',
            'order_id': 'ORD002',
            'pathology_stages': [
                {'stage_code': 'COLLECTION', 'stage_name': '取材', 'start_time': '2026-05-15T08:00:00', 'end_time': '2026-05-15T09:00:00', 'elapsed_hours': 1.0},
                {'stage_code': 'FIXATION', 'stage_name': '固定', 'start_time': '2026-05-15T09:00:00', 'end_time': '2026-05-15T17:00:00', 'elapsed_hours': 8.0},
                # 缺失 DEHYDRATION
                {'stage_code': 'EMBEDDING', 'stage_name': '包埋', 'start_time': '2026-05-15T21:00:00', 'end_time': '2026-05-16T01:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'SECTIONING', 'stage_name': '切片', 'start_time': '2026-05-16T01:00:00', 'end_time': '2026-05-16T05:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'STAINING', 'stage_name': '染色', 'start_time': '2026-05-16T05:00:00', 'end_time': '2026-05-16T13:00:00', 'elapsed_hours': 8.0},
                {'stage_code': 'REVIEWING', 'stage_name': '阅片', 'start_time': '2026-05-16T13:00:00', 'end_time': '2026-05-16T17:00:00', 'elapsed_hours': 4.0},
            ]
        }

        timelines = [builder.build(normal_record), builder.build(missing_record)]
        result = validator.validate_batch(timelines)

        assert result['total'] == 2
        assert result['valid'] == 2  # 都不invalid（非必须模式）
        assert result['warnings'] >= 1


class TestTimelineStatistics:
    """测试时间线统计功能"""

    def test_get_timeline_statistics(self):
        """获取时间线集合的统计信息"""
        builder = TimelineBuilder()

        # 完整标本
        complete_record = {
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

        # 缺失环节标本
        missing_record = {
            'specimen_id': 'SP-002',
            'hospital_id': 'chenxing',
            'patient_id': 'P002',
            'order_id': 'ORD002',
            'pathology_stages': [
                {'stage_code': 'COLLECTION', 'stage_name': '取材', 'start_time': '2026-05-15T08:00:00', 'end_time': '2026-05-15T09:00:00', 'elapsed_hours': 1.0},
                {'stage_code': 'FIXATION', 'stage_name': '固定', 'start_time': '2026-05-15T09:00:00', 'end_time': '2026-05-15T17:00:00', 'elapsed_hours': 8.0},
                # 缺失 DEHYDRATION
                {'stage_code': 'EMBEDDING', 'stage_name': '包埋', 'start_time': '2026-05-15T21:00:00', 'end_time': '2026-05-16T01:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'SECTIONING', 'stage_name': '切片', 'start_time': '2026-05-16T01:00:00', 'end_time': '2026-05-16T05:00:00', 'elapsed_hours': 4.0},
                {'stage_code': 'STAINING', 'stage_name': '染色', 'start_time': '2026-05-16T05:00:00', 'end_time': '2026-05-16T13:00:00', 'elapsed_hours': 8.0},
                {'stage_code': 'REVIEWING', 'stage_name': '阅片', 'start_time': '2026-05-16T13:00:00', 'end_time': '2026-05-16T17:00:00', 'elapsed_hours': 4.0},
            ]
        }

        timelines = [builder.build(complete_record), builder.build(missing_record)]
        stats = get_timeline_statistics(timelines)

        assert stats['total_specimens'] == 2
        assert stats['complete_specimens'] == 1
        assert stats['specimens_with_missing'] == 1
        assert 'dehydration' in stats['stage_missing_counts']
        assert stats['stage_missing_counts']['dehydration'] == 1
        assert stats['avg_total_tat_hours'] is not None


if __name__ == '__main__':
    pytest.main([__file__, '-v'])