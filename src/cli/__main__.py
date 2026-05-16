"""CLI入口 - 支持 python -m src.cli"""

import argparse
import sys
from pathlib import Path
from typing import Optional

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from src.cli.report_generator import (
    main as report_main,
    cmd_report, cmd_alert, cmd_dept_report, cmd_query, cmd_export, cmd_config
)


def cmd_test_webhook(args):
    """测试Webhook连接"""
    from src.notifications.webhook_pusher import test_webhook_url

    url = args.url
    if not url:
        # 尝试从配置文件读取
        import json
        config_path = project_root / "config" / "webhook_config.json"
        if config_path.exists():
            try:
                with open(config_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    url = data.get('webhook_url', '')
            except Exception:
                pass

    if not url:
        print("错误: 未提供 --url 参数，且配置文件中未找到 webhook_url")
        return 1

    print(f"测试Webhook: {url}")
    success = test_webhook_url(url)
    return 0 if success else 1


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

    # test-webhook 命令
    webhook_parser = subparsers.add_parser('test-webhook', help='测试Webhook连接')
    webhook_parser.add_argument('--url', help='Webhook URL（可选，默认使用配置文件中的URL）')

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
    elif args.command == 'test-webhook':
        return cmd_test_webhook(args)
    else:
        print(f"错误: 未知命令: {args.command}")
        return 1


if __name__ == '__main__':
    sys.exit(main() or 0)