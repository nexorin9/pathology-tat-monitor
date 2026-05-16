"""
CLI报告生成器 - 用Rich库输出彩色TAT报表
命令：
  python -m src.cli report --hospital 晨星医院 --date 2026-05-15
  python -m src.cli alert --level critical
  python -m src.cli dept-report --dept 病理科
  python -m src.cli export --format csv --output tat_report.csv
"""

import argparse
import sys
import os
from pathlib import Path
from datetime import datetime
from typing import Optional, List

# 添加项目根目录到sys.path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box

from src.data.db_loader import load_all_hospital_specimens
from src.engine.timeline_builder import TimelineBuilder
from src.engine.tat_calculator import TATCalculator
from src.engine.alert_generator import AlertGenerator, AlertEvent
from src.engine.alert_prioritizer import AlertPrioritizer
from src.config.pathology_stages import STAGE_BY_CODE, STAGE_ORDER, load_thresholds_config, load_spc_config, show_config
from src.utils.logger import setup_logger, get_logger

# 设置日志（不自动创建logs目录，由logger根据父目录存在性决定是否写文件）
logger = setup_logger(
    name="pathology-tat-monitor",
    log_file=str(project_root / "logs" / "app.log"),
    level=os.environ.get("LOG_LEVEL", "INFO")
)


console = Console()


def build_tat_results(specimens: List[dict], hospital_id: Optional[str] = None) -> list:
    """构建TAT计算结果"""
    tb = TimelineBuilder()
    tc = TATCalculator()

    timelines = tb.build_batch(specimens)
    results = tc.calculate_batch(timelines, hospital_id)
    return [r.to_dict() for r in results]


def cmd_report(args):
    """生成TAT汇总报告"""
    logger.info(f"执行 report 命令 - 医院: {args.hospital}, 日期: {args.date}")
    data_dir = project_root / "data"
    specimens_dict = load_all_hospital_specimens(data_dir)
    logger.info(f"已加载 {len(specimens_dict)} 家医院数据")

    # 根据医院名称筛选
    hospital_key = None
    for code, specs in specimens_dict.items():
        if specs and specs[0].get('hospital_name') == args.hospital:
            hospital_key = code
            break

    if hospital_key is None:
        console.print(f"[red]未找到医院: {args.hospital}[/red]")
        logger.warning(f"未找到医院: {args.hospital}")
        return 1

    specimens = specimens_dict[hospital_key]
    logger.info(f"医院 {args.hospital} 加载 {len(specimens)} 条标本记录")

    # 日期过滤
    if args.date:
        target_date = args.date
        specimens = [s for s in specimens if s.get('collection_time', '').startswith(target_date)]

    # 构建TAT结果
    tat_results = build_tat_results(specimens, hospital_key)

    # 计算汇总统计
    total_specimens = len(tat_results)
    overdue_count = sum(1 for r in tat_results if r.get('total_status') == 'overdue')
    warning_count = sum(1 for r in tat_results if r.get('total_status') == 'warning')
    normal_count = total_specimens - overdue_count - warning_count

    avg_tat = sum(r.get('total_tat_hours', 0) or 0 for r in tat_results) / total_specimens if total_specimens else 0

    # 显示报告
    console.print(f"\n[bold cyan]病理TAT汇总报告[/bold cyan] - {args.hospital}")
    console.print(f"日期: {args.date or '全部'} | 标本数: {total_specimens}")

    # 统计表
    stats_table = Table(box=box.ROUNDED)
    stats_table.add_column("指标", style="cyan")
    stats_table.add_column("值", style="magenta")
    stats_table.add_row("总标本数", str(total_specimens))
    stats_table.add_row("正常", f"[green]{normal_count}[/green]")
    stats_table.add_row("警告", f"[yellow]{warning_count}[/yellow]")
    stats_table.add_row("超时", f"[red]{overdue_count}[/red]")
    stats_table.add_row("平均TAT", f"{avg_tat:.1f}h")
    console.print(Panel(stats_table, title="汇总统计"))

    # 环节TAT明细表
    stage_table = Table(title="各环节TAT统计", box=box.ROUNDED)
    stage_table.add_column("环节", style="cyan")
    stage_table.add_column("平均耗时(h)", justify="right", style="magenta")
    stage_table.add_column("超时数", justify="right", style="red")
    stage_table.add_column("状态", justify="center")

    for stage_code in STAGE_ORDER:
        stage_info = STAGE_BY_CODE.get(stage_code, {})
        stage_name = stage_info.get('stage_name', stage_code)

        stage_results = [r for r in tat_results if any(s['stage_code'] == stage_code for s in r.get('stages', []))]

        total_elapsed = 0
        overdue_stages = 0

        for r in stage_results:
            for s in r.get('stages', []):
                if s['stage_code'] == stage_code:
                    elapsed = s.get('elapsed_hours')
                    if elapsed is not None:
                        total_elapsed += elapsed
                        if s.get('status') == 'overdue':
                            overdue_stages += 1
                    break

        avg_elapsed = total_elapsed / len(stage_results) if stage_results else 0

        status = "[green]正常[/green]" if overdue_stages == 0 else f"[red]{overdue_stages}超时[/red]"

        stage_table.add_row(
            stage_name,
            f"{avg_elapsed:.1f}",
            str(overdue_stages),
            status
        )

    console.print(stage_table)

    # Top 3 超时标本
    if args.date:
        overdue_specimens = sorted(
            [r for r in tat_results if r.get('total_status') == 'overdue'],
            key=lambda x: x.get('total_tat_hours', 0) or 0,
            reverse=True
        )[:3]

        if overdue_specimens:
            console.print("\n[bold red]Top 3 超时标本[/bold red]")
            for i, spec in enumerate(overdue_specimens, 1):
                console.print(f"  {i}. {spec['specimen_id']} - TAT: {spec['total_tat_hours']:.1f}h")

    return 0


def cmd_alert(args):
    """生成告警列表"""
    data_dir = project_root / "data"
    specimens_dict = load_all_hospital_specimens(data_dir)

    # 构建所有标本的TAT结果
    all_tat_results = []
    specimens_by_hospital = {}

    for hospital_code, specimens in specimens_dict.items():
        tat_results = build_tat_results(specimens, hospital_code)
        all_tat_results.extend(tat_results)
        specimens_by_hospital[hospital_code] = specimens

    # 生成告警
    gen = AlertGenerator()
    prioritizer = AlertPrioritizer()

    # 根据级别过滤
    min_level = args.level if hasattr(args, 'level') and args.level else None

    alerts = gen.generate_alerts_from_tat(all_tat_results)

    if min_level:
        level_priority = {'critical': 1, 'warning': 2, 'info': 3}
        min_priority = level_priority.get(min_level, 99)
        alerts = [a for a in alerts if level_priority.get(a.alert_level, 99) <= min_priority]

    # 排序
    sorted_alerts = prioritizer.prioritize(alerts, sort_by='level')

    # 显示告警
    summary = prioritizer.get_summary(alerts)

    console.print(f"\n[bold cyan]告警列表[/bold cyan] - 总计: {summary['total']}条")
    console.print(f"  [red]严重: {summary['critical']}条[/red] | [yellow]警告: {summary['warning']}条[/yellow] | [blue]提示: {summary['info']}条[/blue]")

    if not sorted_alerts:
        console.print("[green]暂无告警[/green]")
        return 0

    # 告警详情表
    alert_table = Table(box=box.ROUNDED)
    alert_table.add_column("级别", style="cyan", width=8)
    alert_table.add_column("标本ID", style="magenta")
    alert_table.add_column("环节", style="cyan")
    alert_table.add_column("耗时", justify="right", style="yellow")
    alert_table.add_column("医院", style="white")

    level_colors = {
        'critical': 'red',
        'warning': 'yellow',
        'info': 'blue'
    }

    for alert in sorted_alerts[:20]:  # 最多显示20条
        color = level_colors.get(alert.alert_level, 'white')
        elapsed_str = f"{alert.current_tat_hours:.1f}h" if alert.current_tat_hours else "N/A"

        alert_table.add_row(
            f"[{color}]{alert.alert_level.upper()}[/{color}]",
            alert.specimen_id,
            alert.stage_name,
            elapsed_str,
            alert.hospital_name or alert.hospital_id
        )

    console.print(alert_table)

    if len(sorted_alerts) > 20:
        console.print(f"\n[dim]... 还有 {len(sorted_alerts) - 20} 条告警未显示[/dim]")

    return 0


def cmd_dept_report(args):
    """生成科室整改建议报告"""
    data_dir = project_root / "data"
    specimens_dict = load_all_hospital_specimens(data_dir)

    # 构建所有标本的TAT结果
    all_tat_results = []
    specimens_by_hospital = {}

    for hospital_code, specimens in specimens_dict.items():
        tat_results = build_tat_results(specimens, hospital_code)
        all_tat_results.extend(tat_results)
        specimens_by_hospital[hospital_code] = specimens

    # 生成告警
    gen = AlertGenerator()
    alerts = gen.generate_alerts_from_tat(all_tat_results)

    # 按科室分组
    prioritizer = AlertPrioritizer()
    dept_groups = prioritizer.group_by_dept(alerts)

    console.print(f"\n[bold cyan]科室整改建议报告[/bold cyan]")

    for dept, dept_alerts in dept_groups.items():
        if args.dept and dept != args.dept:
            continue

        console.print(f"\n[bold yellow]科室: {dept}[/bold yellow] (共 {len(dept_alerts)} 条告警)")

        # 按环节分组问题
        stage_groups = prioritizer.group_by_stage(dept_alerts)

        for stage_code, stage_alerts in stage_groups.items():
            critical_count = sum(1 for a in stage_alerts if a.alert_level == 'critical')
            warning_count = sum(1 for a in stage_alerts if a.alert_level == 'warning')

            console.print(f"\n  [cyan]「{stage_code}」[/cyan] 环节: {len(stage_alerts)}条告警", end="")
            if critical_count > 0:
                console.print(f" [red](严重: {critical_count})[/red]", end="")
            if warning_count > 0:
                console.print(f" [yellow](警告: {warning_count})[/yellow]", end="")
            console.print()

            # 获取建议
            if stage_alerts:
                sample_alert = stage_alerts[0]
                console.print(f"    建议: {sample_alert.suggestion}")

    return 0


def cmd_query(args):
    """查询标本信息"""
    data_dir = project_root / "data"
    specimens_dict = load_all_hospital_specimens(data_dir)

    if args.specimen_id:
        # 按标本ID查询
        found = None
        for hospital_code, specimens in specimens_dict.items():
            for spec in specimens:
                if spec.get('specimen_id') == args.specimen_id:
                    found = spec
                    break
            if found:
                break

        if not found:
            console.print(f"[red]未找到标本: {args.specimen_id}[/red]")
            return 1

        # 构建时间线
        tb = TimelineBuilder()
        tc = TATCalculator()

        timeline = tb.build(found)
        tat_result = tc.calculate_specimen_tat(timeline, found.get('hospital_id'))

        console.print(f"\n[bold cyan]标本查询结果[/bold cyan]")
        console.print(f"标本ID: {found['specimen_id']}")
        console.print(f"医院: {found['hospital_name']}")
        console.print(f"科室: {found['dept']}")
        console.print(f"患者ID: {found['patient_id']}")
        console.print(f"总TAT: {tat_result.total_tat_hours:.1f}h" if tat_result.total_tat_hours else "总TAT: N/A")

        # 时间线表格
        stage_table = Table(title="环节时间线", box=box.ROUNDED)
        stage_table.add_column("环节", style="cyan")
        stage_table.add_column("开始时间", style="white")
        stage_table.add_column("结束时间", style="white")
        stage_table.add_column("耗时(h)", justify="right", style="magenta")
        stage_table.add_column("状态", justify="center")

        for stage_res in tat_result.stage_results:
            status_color = {
                'normal': 'green',
                'warning': 'yellow',
                'overdue': 'red'
            }.get(stage_res.status.value, 'white')

            start_str = "-"
            end_str = "-"
            for s in found.get('pathology_stages', []):
                if s.get('stage_code') == stage_res.stage_code.upper():
                    start_str = s.get('start_time', '-')[:19] if s.get('start_time') else '-'
                    end_str = s.get('end_time', '-')[:19] if s.get('end_time') else '-'
                    break

            stage_table.add_row(
                stage_res.stage_name,
                start_str,
                end_str,
                f"{stage_res.elapsed_hours:.1f}" if stage_res.elapsed_hours else "N/A",
                f"[{status_color}]{stage_res.status.value}[/{status_color}]"
            )

        console.print(stage_table)

    elif args.patient_id:
        # 按患者ID查询
        console.print(f"\n[bold cyan]患者: {args.patient_id}[/bold cyan] 的所有标本")

        found_specimens = []
        for hospital_code, specimens in specimens_dict.items():
            for spec in specimens:
                if spec.get('patient_id') == args.patient_id:
                    found_specimens.append(spec)

        if not found_specimens:
            console.print("[yellow]未找到该患者的标本[/yellow]")
            return 0

        tb = TimelineBuilder()
        tc = TATCalculator()

        for spec in found_specimens:
            timeline = tb.build(spec)
            tat_result = tc.calculate_specimen_tat(timeline, spec.get('hospital_id'))
            status_str = f"[red]{tat_result.total_status.value}[/red]" if tat_result.total_status.value != 'normal' else "[green]正常[/green]"
            console.print(f"  {spec['specimen_id']} | {spec['hospital_name']} | TAT: {tat_result.total_tat_hours:.1f}h | {status_str}")

    elif args.date_range:
        # 按日期范围查询
        date_start, date_end = args.date_range.split()
        console.print(f"\n[bold cyan]日期范围: {date_start} ~ {date_end}[/bold cyan]")

        all_specimens = []
        for hospital_code, specimens in specimens_dict.items():
            for spec in specimens:
                coll_time = spec.get('collection_time', '')[:10]
                if date_start <= coll_time <= date_end:
                    all_specimens.append(spec)

        console.print(f"共找到 {len(all_specimens)} 条标本记录")

        # 统计
        tb = TimelineBuilder()
        tc = TATCalculator()

        timelines = tb.build_batch(all_specimens)
        tat_results = tc.calculate_batch(timelines)

        overdue = sum(1 for r in tat_results if r.total_status.value == 'overdue')
        warning = sum(1 for r in tat_results if r.total_status.value == 'warning')
        normal = len(tat_results) - overdue - warning

        console.print(f"  [green]正常: {normal}[/green] | [yellow]警告: {warning}[/yellow] | [red]超时: {overdue}[/red]")

    else:
        console.print("[red]请指定查询条件: --specimen-id, --patient-id 或 --date-range[/red]")
        return 1

    return 0


def cmd_export(args):
    """导出数据"""
    data_dir = project_root / "data"
    specimens_dict = load_all_hospital_specimens(data_dir)

    output_path = Path(args.output)
    format_type = args.format

    if format_type == 'csv':
        import csv
        # 收集所有数据
        rows = []
        for hospital_code, specimens in specimens_dict.items():
            tb = TimelineBuilder()
            tc = TATCalculator()
            timelines = tb.build_batch(specimens)
            results = tc.calculate_batch(timelines)

            for r in results:
                rows.append({
                    'specimen_id': r.specimen_id,
                    'hospital_id': r.hospital_id,
                    'patient_id': r.patient_id,
                    'total_tat_hours': r.total_tat_hours,
                    'total_status': r.total_status.value,
                    'hospital_code': hospital_code,
                })

        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=['specimen_id', 'hospital_id', 'patient_id', 'total_tat_hours', 'total_status', 'hospital_code'])
            writer.writeheader()
            writer.writerows(rows)

        console.print(f"[green]已导出 {len(rows)} 条记录到 {output_path}[/green]")

    elif format_type == 'json':
        all_alerts = []
        for hospital_code, specimens in specimens_dict.items():
            tb = TimelineBuilder()
            tc = TATCalculator()
            gen = AlertGenerator()

            timelines = tb.build_batch(specimens)
            results = tc.calculate_batch(timelines)
            tat_dicts = [r.to_dict() for r in results]

            alerts = gen.generate_alerts_from_tat(tat_dicts)
            all_alerts.extend(alerts)

        with open(output_path, 'w', encoding='utf-8') as f:
            import json
            json.dump([a.to_dict() for a in all_alerts], f, ensure_ascii=False, indent=2)

        console.print(f"[green]已导出 {len(all_alerts)} 条告警到 {output_path}[/green]")

    elif format_type == 'markdown':
        # 生成科室整改建议Markdown
        all_tat_results = []
        for hospital_code, specimens in specimens_dict.items():
            tb = TimelineBuilder()
            tc = TATCalculator()
            timelines = tb.build_batch(specimens)
            results = tc.calculate_batch(timelines)
            all_tat_results.extend([r.to_dict() for r in results])

        gen = AlertGenerator()
        prioritizer = AlertPrioritizer()
        alerts = gen.generate_alerts_from_tat(all_tat_results)
        dept_groups = prioritizer.group_by_dept(alerts)

        md_lines = ["# 科室整改建议报告\n", f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"]

        for dept, dept_alerts in dept_groups.items():
            md_lines.append(f"\n## {dept}\n")
            stage_groups = prioritizer.group_by_stage(dept_alerts)

            for stage_code, stage_alerts in stage_groups.items():
                md_lines.append(f"\n### 「{stage_code}」环节\n")
                md_lines.append(f"- 告警数量: {len(stage_alerts)}")
                critical = sum(1 for a in stage_alerts if a.alert_level == 'critical')
                warning = sum(1 for a in stage_alerts if a.alert_level == 'warning')
                md_lines.append(f"- 严重: {critical} | 警告: {warning}\n")
                if stage_alerts:
                    md_lines.append(f"- 建议: {stage_alerts[0].suggestion}\n")

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(md_lines))

        console.print(f"[green]已导出科室整改建议到 {output_path}[/green]")

    return 0


def cmd_config(args):
    """配置管理命令"""
    if args.show:
        config_str = show_config()
        console.print(Panel(config_str, title="当前配置"))
        return 0

    if args.reload:
        load_thresholds_config(force_reload=True)
        load_spc_config(force_reload=True)
        console.print("[green]配置已重新加载[/green]")
        return 0

    console.print("[yellow]请指定 --show 或 --reload[/yellow]")
    return 1


def main():
    parser = argparse.ArgumentParser(description="病理TAT监控CLI工具")
    subparsers = parser.add_subparsers(dest='command', help='子命令')

    # report 命令
    report_parser = subparsers.add_parser('report', help='生成TAT汇总报告')
    report_parser.add_argument('--hospital', required=True, help='医院名称')
    report_parser.add_argument('--date', help='日期 (YYYY-MM-DD)')
    report_parser.add_argument('--sort', choices=['tat_descending', 'specimen_id'], help='排序方式')

    # alert 命令
    alert_parser = subparsers.add_parser('alert', help='生成告警列表')
    alert_parser.add_argument('--level', choices=['critical', 'warning', 'info'], help='告警级别过滤')

    # dept-report 命令
    dept_parser = subparsers.add_parser('dept-report', help='生成科室整改建议报告')
    dept_parser.add_argument('--dept', help='科室名称')

    # query 命令
    query_parser = subparsers.add_parser('query', help='查询标本信息')
    query_parser.add_argument('--specimen-id', help='标本ID')
    query_parser.add_argument('--patient-id', help='患者ID')
    query_parser.add_argument('--date-range', help='日期范围 (YYYY-MM-DD YYYY-MM-DD)')

    # export 命令
    export_parser = subparsers.add_parser('export', help='导出数据')
    export_parser.add_argument('--format', required=True, choices=['csv', 'json', 'markdown'], help='导出格式')
    export_parser.add_argument('--output', required=True, help='输出文件路径')

    # config 命令
    config_parser = subparsers.add_parser('config', help='配置管理')
    config_parser.add_argument('--show', action='store_true', help='显示当前配置')
    config_parser.add_argument('--reload', action='store_true', help='重新加载配置文件')

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 0

    # 执行对应命令
    if args.command == 'report':
        return cmd_report(args)
    elif args.command == 'alert':
        return cmd_alert(args)
    elif args.command == 'dept-report':
        return cmd_dept_report(args)
    elif args.command == 'query':
        return cmd_query(args)
    elif args.command == 'export':
        return cmd_export(args)
    elif args.command == 'config':
        return cmd_config(args)
    else:
        console.print(f"[red]未知命令: {args.command}[/red]")
        return 1


if __name__ == '__main__':
    sys.exit(main() or 0)