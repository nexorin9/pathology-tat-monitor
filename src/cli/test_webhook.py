"""
CLI测试Webhook连接
命令：python -m src.cli test-webhook --url https://example.com/hook
"""

import argparse
import sys
from pathlib import Path

# 添加项目根目录到sys.path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from src.notifications.webhook_pusher import test_webhook_url


def main():
    parser = argparse.ArgumentParser(description="测试Webhook连接")
    parser.add_argument('--url', required=True, help='Webhook URL')
    args = parser.parse_args()

    print(f"测试Webhook: {args.url}")
    success = test_webhook_url(args.url)

    if success:
        print("\n✓ Webhook连接成功")
        return 0
    else:
        print("\n✗ Webhook连接失败")
        return 1


if __name__ == '__main__':
    sys.exit(main() or 0)