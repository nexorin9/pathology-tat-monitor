"""
测试用例：SPC引擎（EWMA控制图）
验证SPC引擎的正确性
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.engine.spc_engine import (
    SPCEngine,
    SPCStageResult,
    calculate_historical_stats,
    EWMAParams
)


class TestSPCEngine:
    """测试 SPCEngine 类"""

    def test_calculate_ewma_normal_data(self):
        """正常数据 → in_control"""
        engine = SPCEngine(lambda_=0.3, sigma_multiplier=3.0)

        # 正常波动的数据（均值约为10，标准差约2）
        values = [10.0, 11.0, 9.0, 10.5, 10.0, 10.2, 9.8, 10.1]

        ewma_value, mean, std, ucl, lcl = engine.calculate_ewma(values)

        assert mean == pytest.approx(10.0, abs=0.1)
        assert std > 0
        # EWMA值应该在控制限内
        assert lcl <= ewma_value <= ucl

    def test_calculate_ewma_systematic_drift(self):
        """系统性漂移数据 → 检测到漂移"""
        engine = SPCEngine(lambda_=0.3, sigma_multiplier=3.0)

        # 数据呈现显著上升趋势
        values = [10.0, 10.2, 10.1, 10.3, 12.0, 13.5, 15.0, 16.0, 18.0, 20.0]

        ewma_value, mean, std, ucl, lcl = engine.calculate_ewma(values)

        # EWMA值应该被拉高（最终EWMA反映近期趋势）
        assert ewma_value > mean
        # 漂移应该被检测到（EWMA值显著高于初始值）
        assert ewma_value > 15.0  # EWMA应该反映近期的上升趋势

    def test_calculate_ewma_empty_values(self):
        """空数据 → 返回0值"""
        engine = SPCEngine()

        ewma_value, mean, std, ucl, lcl = engine.calculate_ewma([])

        assert ewma_value == 0.0
        assert mean == 0.0
        assert std == 0.0

    def test_evaluate_spc_status_in_control(self):
        """正常状态 → in_control"""
        engine = SPCEngine()

        # EWMA值在控制限内
        status = engine.evaluate_spc_status(
            ewma_value=10.0,
            ucl=15.0,
            lcl=5.0,
            mean=10.0
        )

        assert status == "in_control"

    def test_evaluate_spc_status_out_of_control(self):
        """EWMA超出控制限 → out_of_control"""
        engine = SPCEngine()

        # EWMA值超出UCL
        status = engine.evaluate_spc_status(
            ewma_value=20.0,
            ucl=15.0,
            lcl=5.0,
            mean=10.0
        )

        assert status == "out_of_control"

    def test_evaluate_spc_status_warning(self):
        """EWMA值在警告区 → warning"""
        engine = SPCEngine()

        # EWMA值超出均值但未超UCL（接近控制限）
        status = engine.evaluate_spc_status(
            ewma_value=14.0,
            ucl=15.0,
            lcl=5.0,
            mean=10.0
        )

        # 14在13.33-15之间，属于warning区
        assert status == "warning"

    def test_detect_drift_upward(self):
        """检测上升漂移"""
        engine = SPCEngine()

        # 前期稳定，后期上升
        history = [10.0, 10.1, 10.0, 10.2, 10.1, 12.0, 13.0, 14.0, 15.0]

        is_drifted, direction = engine.detect_drift(history, window_size=5)

        assert is_drifted is True
        assert direction == "up"

    def test_detect_drift_downward(self):
        """检测下降漂移"""
        engine = SPCEngine()

        # 前期高，后期下降
        history = [15.0, 14.5, 14.0, 13.5, 13.0, 10.0, 9.5, 9.0, 8.5]

        is_drifted, direction = engine.detect_drift(history, window_size=5)

        assert is_drifted is True
        assert direction == "down"

    def test_detect_drift_no_drift(self):
        """无漂移"""
        engine = SPCEngine()

        # 稳定数据
        history = [10.0, 10.1, 9.9, 10.0, 10.2, 10.1, 9.9, 10.0, 10.1]

        is_drifted, direction = engine.detect_drift(history, window_size=5)

        assert is_drifted is False
        assert direction is None

    def test_detect_drift_insufficient_data(self):
        """数据不足 → 无漂移"""
        engine = SPCEngine()

        # 数据少于window_size
        history = [10.0, 10.1, 10.0]

        is_drifted, direction = engine.detect_drift(history, window_size=5)

        assert is_drifted is False

    def test_calculate_stage_spc_normal(self):
        """单个环节SPC计算：正常数据"""
        engine = SPCEngine(lambda_=0.3, sigma_multiplier=3.0)

        # 正常波动的环节数据
        tat_values = [6.0, 6.5, 5.8, 6.2, 6.0, 6.3, 5.9, 6.1]

        result = engine.calculate_stage_spc(
            stage_code='sampling',
            stage_name='取材',
            hospital_id='chenxing',
            tat_values=tat_values
        )

        assert isinstance(result, SPCStageResult)
        assert result.stage_code == 'sampling'
        assert result.hospital_id == 'chenxing'
        assert result.count == 8
        assert result.status in ['in_control', 'warning']  # 正常应该in_control或warning
        assert result.ewma_value is not None

    def test_calculate_stage_spc_out_of_control(self):
        """单个环节SPC计算：系统性漂移"""
        engine = SPCEngine(lambda_=0.3, sigma_multiplier=3.0)

        # 漂移数据
        tat_values = [6.0, 6.2, 6.1, 6.3, 8.0, 9.5, 11.0, 12.0]

        result = engine.calculate_stage_spc(
            stage_code='dehydration',
            stage_name='脱水',
            hospital_id='chenxing',
            tat_values=tat_values
        )

        assert result.status in ['warning', 'out_of_control']
        assert result.is_drifted is True
        assert result.drift_direction == "up"

    def test_calculate_stage_spc_empty(self):
        """空数据 → in_control"""
        engine = SPCEngine()

        result = engine.calculate_stage_spc(
            stage_code='sampling',
            stage_name='取材',
            hospital_id='chenxing',
            tat_values=[]
        )

        assert result.status == "in_control"  # 无数据视为正常

    def test_calculate_batch_spc(self):
        """批量计算多环节SPC"""
        engine = SPCEngine(lambda_=0.3, sigma_multiplier=3.0)

        stage_data = {
            'sampling': [6.0, 6.5, 5.8, 6.2, 6.0, 6.3, 5.9, 6.1],
            'fixation': [8.0, 8.5, 7.9, 8.2, 8.1, 8.4, 8.0, 8.2],
            'dehydration': [6.0, 6.2, 6.1, 6.3, 8.0, 9.5, 11.0, 12.0],  # 漂移
        }

        stage_names = {
            'sampling': '取材',
            'fixation': '固定',
            'dehydration': '脱水',
        }

        results = engine.calculate_batch_spc(
            stage_data=stage_data,
            hospital_id='chenxing',
            stage_names=stage_names
        )

        assert len(results) == 3
        # 找到脱水环节的结果
        dehydration_result = next(r for r in results if r.stage_code == 'dehydration')
        assert dehydration_result.is_drifted is True


class TestCalculateHistoricalStats:
    """测试历史统计计算"""

    def test_calculate_historical_stats_normal(self):
        """正常数据统计"""
        values = [6.0, 6.5, 5.8, 6.2, 6.0, 6.3, 5.9, 6.1]

        stats = calculate_historical_stats(values)

        assert 'mean' in stats
        assert 'std' in stats
        assert 'min' in stats
        assert 'max' in stats
        assert 'median' in stats
        assert 'p95' in stats

        assert stats['mean'] == pytest.approx(6.1, abs=0.1)
        assert stats['min'] == 5.8
        assert stats['max'] == 6.5

    def test_calculate_historical_stats_empty(self):
        """空数据 → 返回零值"""
        stats = calculate_historical_stats([])

        assert stats['mean'] == 0
        assert stats['std'] == 0


class TestEWMAParams:
    """测试 EWMA 参数类"""

    def test_default_params(self):
        """默认参数"""
        params = EWMAParams()

        assert params.lambda_ == 0.3
        assert params.sigma_multiplier == 3.0
        assert params.target is None

    def test_custom_params(self):
        """自定义参数"""
        params = EWMAParams(lambda_=0.5, sigma_multiplier=2.5, target=10.0)

        assert params.lambda_ == 0.5
        assert params.sigma_multiplier == 2.5
        assert params.target == 10.0


if __name__ == '__main__':
    pytest.main([__file__, '-v'])