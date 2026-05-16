"""
SPC汇总器 - 跨医院SPC汇总
实现同型号设备/同科室TAT横向对比
"""

from typing import List, Dict, Optional
from dataclasses import dataclass

from src.engine.spc_engine import SPCEngine, SPCStageResult, calculate_historical_stats


@dataclass
class HospitalSPCSummary:
    """医院SPC汇总"""
    hospital_id: str
    hospital_name: str
    overall_status: str  # in_control / warning / out_of_control
    stage_count: int
    in_control_count: int
    warning_count: int
    out_of_control_count: int
    critical_stages: List[str]  # 超限的环节列表
    drift_stages: List[str]  # 漂移中的环节列表


@dataclass
class CrossHospitalComparison:
    """跨医院对比结果"""
    stage_code: str
    stage_name: str
    hospital_results: List[SPCStageResult]
    # 横向对比统计
    industry_mean: float  # 行业平均（所有医院该环节的均值）
    industry_std: float   # 行业标准差
    best_hospital: Optional[str]  # 表现最好的医院
    worst_hospital: Optional[str]  # 表现最差的医院
    # 是否需要关注
    needs_attention: bool = False


class SPCAggregator:
    """SPC汇总器"""

    def __init__(self, lambda_: float = 0.3, sigma_multiplier: float = 3.0):
        self.spc_engine = SPCEngine(lambda_=lambda_, sigma_multiplier=sigma_multiplier)

    def aggregate_hospital_spc(
        self,
        hospital_id: str,
        hospital_name: str,
        stage_results: List[SPCStageResult],
    ) -> HospitalSPCSummary:
        """
        汇总单个医院的SPC状态

        Args:
            hospital_id: 医院ID
            hospital_name: 医院名称
            stage_results: 该医院各环节SPC结果

        Returns:
            HospitalSPCSummary: 医院SPC汇总
        """
        in_control = sum(1 for r in stage_results if r.status == "in_control")
        warning = sum(1 for r in stage_results if r.status == "warning")
        out_of_control = sum(1 for r in stage_results if r.status == "out_of_control")

        critical = [r.stage_name for r in stage_results if r.status == "out_of_control"]
        drift = [r.stage_name for r in stage_results if r.is_drifted]

        # 总体状态：优先使用最严重的
        if out_of_control > 0:
            overall = "out_of_control"
        elif warning > 0:
            overall = "warning"
        else:
            overall = "in_control"

        return HospitalSPCSummary(
            hospital_id=hospital_id,
            hospital_name=hospital_name,
            overall_status=overall,
            stage_count=len(stage_results),
            in_control_count=in_control,
            warning_count=warning,
            out_of_control_count=out_of_control,
            critical_stages=critical,
            drift_stages=drift,
        )

    def compare_cross_hospital(
        self,
        stage_code: str,
        stage_name: str,
        stage_results: List[SPCStageResult],
    ) -> CrossHospitalComparison:
        """
        跨医院横向对比

        Args:
            stage_code: 环节代码
            stage_name: 环节名称
            stage_results: 各医院该环节的SPC结果

        Returns:
            CrossHospitalComparison: 横向对比结果
        """
        if not stage_results:
            return CrossHospitalComparison(
                stage_code=stage_code,
                stage_name=stage_name,
                hospital_results=[],
                industry_mean=0,
                industry_std=0,
                best_hospital=None,
                worst_hospital=None,
            )

        # 收集所有医院的EWMA值（作为性能指标）
        ewma_values = [(r.hospital_id, r.ewma_value) for r in stage_results if r.ewma_value is not None]

        if ewma_values:
            hospital_ids = [h[0] for h in ewma_values]
            values = [h[1] for h in ewma_values]

            # 找出最好/最差医院（EWMA值越低越好）
            sorted_by_perf = sorted(zip(values, hospital_ids))
            best_idx = sorted_by_perf[0][1] if sorted_by_perf else None
            worst_idx = sorted_by_perf[-1][1] if sorted_by_perf else None
        else:
            best_idx = None
            worst_idx = None

        # 计算行业均值和标准差（基于各医院的均值）
        means = [r.mean for r in stage_results if r.mean > 0]
        if means:
            industry_mean = sum(means) / len(means)
            if len(means) > 1:
                variance = sum((m - industry_mean) ** 2 for m in means) / (len(means) - 1)
                industry_std = variance ** 0.5
            else:
                industry_std = 0
        else:
            industry_mean = 0
            industry_std = 0

        # 判断是否需要关注（任意医院超限）
        needs_attention = any(r.status == "out_of_control" for r in stage_results)

        return CrossHospitalComparison(
            stage_code=stage_code,
            stage_name=stage_name,
            hospital_results=stage_results,
            industry_mean=round(industry_mean, 2),
            industry_std=round(industry_std, 2),
            best_hospital=best_idx,
            worst_hospital=worst_idx,
            needs_attention=needs_attention,
        )

    def generate_drift_report(
        self,
        all_results: Dict[str, List[SPCStageResult]],
        stage_names: Dict[str, str],
    ) -> Dict[str, any]:
        """
        生成漂移报告

        Args:
            all_results: {hospital_id: [SPCStageResult]} - 各医院SPC结果
            stage_names: 环节名称映射

        Returns:
            dict: 漂移报告
        """
        drift_report = {
            "total_drifted_hospitals": 0,
            "total_drifted_stages": 0,
            "drift_details": [],
        }

        for hospital_id, results in all_results.items():
            hospital_drifts = [r for r in results if r.is_drifted]
            if hospital_drifts:
                drift_report["total_drifted_hospitals"] += 1
                drift_report["total_drifted_stages"] += len(hospital_drifts)

                for r in hospital_drifts:
                    drift_report["drift_details"].append({
                        "hospital_id": hospital_id,
                        "stage_code": r.stage_code,
                        "stage_name": r.stage_name,
                        "direction": r.drift_direction,
                        "mean": r.mean,
                        "ewma_value": r.ewma_value,
                        "ucl": r.ucl,
                        "lcl": r.lcl,
                    })

        return drift_report


# 便捷函数
def quick_spc_check(
    tat_values: List[float],
    lambda_: float = 0.3,
) -> Dict[str, any]:
    """
    快速SPC检查（单环节单医院）

    Args:
        tat_values: TAT值列表
        lambda_: 平滑系数

    Returns:
        dict: SPC状态摘要
    """
    engine = SPCEngine(lambda_=lambda_)

    if not tat_values:
        return {
            "status": "in_control",
            "message": "无数据",
        }

    ewma, mean, std, ucl, lcl = engine.calculate_ewma(tat_values)
    status = engine.evaluate_spc_status(ewma, ucl, lcl, mean)

    stats = calculate_historical_stats(tat_values)

    return {
        "status": status,
        "ewma_value": round(ewma, 2),
        "mean": round(mean, 2),
        "std": round(std, 2),
        "ucl": round(ucl, 2),
        "lcl": round(lcl, 2),
        "count": len(tat_values),
        "stats": stats,
    }