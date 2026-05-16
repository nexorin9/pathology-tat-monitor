"""
数据导出模块 - 支持CLI和Web端导出TAT报告、告警记录、科室整改建议
导出格式：CSV、JSON、Markdown
"""

import csv
import json
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional

from src.data.db_loader import load_all_hospital_specimens
from src.engine.timeline_builder import TimelineBuilder
from src.engine.tat_calculator import TATCalculator
from src.engine.alert_generator import AlertGenerator
from src.engine.alert_prioritizer import AlertPrioritizer


class Exporter:
    """数据导出器"""

    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.specimens_dict = load_all_hospital_specimens(data_dir)

    def export_csv(self, output_path: Path) -> int:
        """导出TAT汇总为CSV格式"""
        rows = []
        for hospital_code, specimens in self.specimens_dict.items():
            tb = TimelineBuilder()
            tc = TATCalculator()
            timelines = tb.build_batch(specimens)
            results = tc.calculate_batch(timelines)

            for r in results:
                rows.append({
                    'specimen_id': r.specimen_id,
                    'hospital_id': r.hospital_id,
                    'patient_id': r.patient_id,
                    'total_tat_hours': round(r.total_tat_hours, 2) if r.total_tat_hours else 0,
                    'total_status': r.total_status.value,
                    'hospital_code': hospital_code,
                    'collection_time': r.collection_time[:10] if r.collection_time else '',
                })

        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=[
                'specimen_id', 'hospital_id', 'patient_id', 'total_tat_hours',
                'total_status', 'hospital_code', 'collection_time'
            ])
            writer.writeheader()
            writer.writerows(rows)

        return len(rows)

    def export_json(self, output_path: Path, include_alerts: bool = True) -> int:
        """导出告警记录为JSON格式"""
        all_alerts = []

        for hospital_code, specimens in self.specimens_dict.items():
            tb = TimelineBuilder()
            tc = TATCalculator()
            gen = AlertGenerator()

            timelines = tb.build_batch(specimens)
            results = tc.calculate_batch(timelines)
            tat_dicts = [r.to_dict() for r in results]

            alerts = gen.generate_alerts_from_tat(tat_dicts)
            all_alerts.extend(alerts)

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump([a.to_dict() for a in all_alerts], f, ensure_ascii=False, indent=2)

        return len(all_alerts)

    def export_markdown(self, output_path: Path) -> int:
        """导出科室整改建议为Markdown格式"""
        all_tat_results = []
        for hospital_code, specimens in self.specimens_dict.items():
            tb = TimelineBuilder()
            tc = TATCalculator()
            timelines = tb.build_batch(specimens)
            results = tc.calculate_batch(timelines)
            all_tat_results.extend([r.to_dict() for r in results])

        gen = AlertGenerator()
        prioritizer = AlertPrioritizer()
        alerts = gen.generate_alerts_from_tat(all_tat_results)
        dept_groups = prioritizer.group_by_dept(alerts)

        md_lines = [
            "# 科室整改建议报告",
            f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "---",
            ""
        ]

        for dept, dept_alerts in dept_groups.items():
            md_lines.append(f"## {dept}")
            md_lines.append(f"**告警总数**: {len(dept_alerts)}条")

            stage_groups = prioritizer.group_by_stage(dept_alerts)

            for stage_code, stage_alerts in stage_groups.items():
                md_lines.append(f"\n### 「{stage_code}」环节")
                md_lines.append(f"- 告警数量: {len(stage_alerts)}")

                critical = sum(1 for a in stage_alerts if a.alert_level == 'critical')
                warning = sum(1 for a in stage_alerts if a.alert_level == 'warning')
                info = sum(1 for a in stage_alerts if a.alert_level == 'info')

                md_lines.append(f"- 严重: {critical} | 警告: {warning} | 提示: {info}")

                if stage_alerts:
                    sample = stage_alerts[0]
                    md_lines.append(f"- 典型建议: {sample.suggestion}")

                md_lines.append("")

            md_lines.append("---")

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(md_lines))

        return len(dept_groups)

    def export_specimens_json(self, output_path: Path, hospital: Optional[str] = None) -> int:
        """导出标本数据为JSON格式（用于Web下载）"""
        specimens_list = []

        for hosp_code, specimens in self.specimens_dict.items():
            if hospital and specimens and specimens[0].get('hospital_name') != hospital:
                continue
            specimens_list.extend(specimens)

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(specimens_list, f, ensure_ascii=False, indent=2)

        return len(specimens_list)


def export_tat_summary_csv(data_dir: Path, output_path: Path) -> Dict[str, Any]:
    """导出TAT汇总CSV（供CLI和Web共用）"""
    exporter = Exporter(data_dir)
    count = exporter.export_csv(output_path)
    return {'success': True, 'count': count, 'path': str(output_path)}


def export_alerts_json(data_dir: Path, output_path: Path) -> Dict[str, Any]:
    """导出告警JSON（供CLI和Web共用）"""
    exporter = Exporter(data_dir)
    count = exporter.export_json(output_path)
    return {'success': True, 'count': count, 'path': str(output_path)}


def export_dept_report_markdown(data_dir: Path, output_path: Path) -> Dict[str, Any]:
    """导出科室整改建议Markdown（供CLI和Web共用）"""
    exporter = Exporter(data_dir)
    dept_count = exporter.export_markdown(output_path)
    return {'success': True, 'dept_count': dept_count, 'path': str(output_path)}