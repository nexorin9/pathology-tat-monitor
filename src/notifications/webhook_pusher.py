"""
Webhook推送器
当触发critical告警时，主动推送HTTP请求到指定URL
"""

import asyncio
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, List, Dict
from datetime import datetime
import sys

# 添加项目根目录到sys.path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from src.engine.alert_generator import AlertEvent


logger = logging.getLogger(__name__)


@dataclass
class WebhookConfig:
    """Webhook配置"""
    webhook_url: str
    retry_count: int = 3
    timeout: int = 10  # 秒
    enabled: bool = True


@dataclass
class WebhookPayload:
    """Webhook发送的数据载荷"""
    event_type: str = "tat_alert"
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    specimen_id: str = ""
    hospital: str = ""
    dept: str = ""
    alert_level: str = ""
    message: str = ""
    alert_details: Optional[Dict] = None

    def to_dict(self) -> dict:
        return {
            "event_type": self.event_type,
            "timestamp": self.timestamp,
            "specimen_id": self.specimen_id,
            "hospital": self.hospital,
            "dept": self.dept,
            "alert_level": self.alert_level,
            "message": self.message,
            "alert_details": self.alert_details
        }


class WebhookPusher:
    """Webhook推送器"""

    def __init__(self, config_path: Optional[Path] = None):
        """
        初始化Webhook推送器

        Args:
            config_path: 配置文件路径，默认使用 config/webhook_config.json
        """
        self.config_path = config_path or (project_root / "config" / "webhook_config.json")
        self.config: Optional[WebhookConfig] = None
        self._load_config()

    def _load_config(self) -> None:
        """加载配置文件"""
        if not self.config_path.exists():
            logger.warning(f"Webhook配置文件不存在: {self.config_path}，将使用默认配置")
            self.config = None
            return

        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                self.config = WebhookConfig(
                    webhook_url=data.get('webhook_url', ''),
                    retry_count=data.get('retry_count', 3),
                    timeout=data.get('timeout', 10),
                    enabled=data.get('enabled', True)
                )
                logger.info(f"Webhook配置加载成功: {self.config.webhook_url}")
        except Exception as e:
            logger.error(f"加载Webhook配置失败: {e}")
            self.config = None

    def _build_payload(self, alert: AlertEvent) -> WebhookPayload:
        """
        构建Webhook载荷

        Args:
            alert: 告警事件

        Returns:
            WebhookPayload: 载荷数据
        """
        return WebhookPayload(
            specimen_id=alert.specimen_id,
            hospital=alert.hospital_name or alert.hospital_id,
            dept=alert.dept,
            alert_level=alert.alert_level,
            message=alert.alert_reason,
            alert_details=alert.to_dict()
        )

    async def _send_async(self, url: str, payload: dict, timeout: int = 10) -> bool:
        """
        异步发送HTTP POST请求

        Args:
            url: 目标URL
            payload: 请求体数据
            timeout: 超时时间（秒）

        Returns:
            bool: 是否成功
        """
        try:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    url,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=timeout)
                ) as response:
                    if response.status < 400:
                        logger.info(f"Webhook发送成功: {url}")
                        return True
                    else:
                        logger.warning(f"Webhook返回错误状态: {response.status}")
                        return False
        except ImportError:
            # aiohttp未安装，回退到同步方式
            logger.warning("aiohttp未安装，使用同步方式发送Webhook")
            return self._send_sync(url, payload, timeout)
        except Exception as e:
            logger.error(f"Webhook发送失败: {e}")
            return False

    def _send_sync(self, url: str, payload: dict, timeout: int = 10) -> bool:
        """
        同步发送HTTP POST请求（使用urllib）

        Args:
            url: 目标URL
            payload: 请求体数据
            timeout: 超时时间（秒）

        Returns:
            bool: 是否成功
        """
        import urllib.request
        import urllib.error

        try:
            data = json.dumps(payload).encode('utf-8')
            req = urllib.request.Request(
                url,
                data=data,
                headers={'Content-Type': 'application/json'}
            )
            with urllib.request.urlopen(req, timeout=timeout) as response:
                if response.status < 400:
                    logger.info(f"Webhook发送成功: {url}")
                    return True
                else:
                    logger.warning(f"Webhook返回错误状态: {response.status}")
                    return False
        except urllib.error.URLError as e:
            logger.error(f"Webhook发送失败（URL错误）: {e}")
            return False
        except Exception as e:
            logger.error(f"Webhook发送失败: {e}")
            return False

    def push_alert(self, alert: AlertEvent) -> bool:
        """
        推送单个告警（同步接口）

        Args:
            alert: 告警事件

        Returns:
            bool: 是否成功
        """
        if not self.config or not self.config.enabled:
            logger.debug("Webhook未启用或未配置，跳过推送")
            return True

        if not self.config.webhook_url:
            logger.warning("Webhook URL未配置，跳过推送")
            return True

        payload = self._build_payload(alert).to_dict()

        for attempt in range(self.config.retry_count):
            if asyncio.iscoroutinefunction(self._send_async):
                # 如果在异步环境中，尝试获取事件循环
                try:
                    loop = asyncio.get_event_loop()
                    if loop.is_running():
                        # 如果事件循环正在运行，创建任务
                        future = asyncio.create_task(
                            self._send_async(self.config.webhook_url, payload, self.config.timeout)
                        )
                        # 同步等待完成（简化处理）
                        return future.result()
                    else:
                        success = loop.run_until_complete(
                            self._send_async(self.config.webhook_url, payload, self.config.timeout)
                        )
                        return success
                except RuntimeError:
                    # 没有事件循环，使用同步方式
                    return self._send_sync(self.config.webhook_url, payload, self.config.timeout)
            else:
                success = self._send_sync(self.config.webhook_url, payload, self.config.timeout)
                if success:
                    return True
                if attempt < self.config.retry_count - 1:
                    logger.warning(f"Webhook推送失败，{attempt + 1}/{self.config.retry_count}，重试中...")

        logger.error(f"Webhook推送最终失败，已重试{self.config.retry_count}次")
        return False

    def push_alerts_batch(self, alerts: List[AlertEvent]) -> Dict[str, int]:
        """
        批量推送告警

        Args:
            alerts: 告警事件列表

        Returns:
            dict: {success: 成功数, failed: 失败数}
        """
        success_count = 0
        failed_count = 0

        for alert in alerts:
            if self.push_alert(alert):
                success_count += 1
            else:
                failed_count += 1

        return {"success": success_count, "failed": failed_count}

    def test_connection(self, url: Optional[str] = None) -> bool:
        """
        测试Webhook连接

        Args:
            url: 测试用的URL，默认使用配置中的URL

        Returns:
            bool: 是否成功
        """
        test_url = url or (self.config.webhook_url if self.config else None)
        if not test_url:
            print("错误: 未配置Webhook URL")
            return False

        test_payload = WebhookPayload(
            event_type="test",
            message="这是一条测试消息，用于验证Webhook连接"
        ).to_dict()

        print(f"正在测试Webhook连接: {test_url}")
        success = self._send_sync(test_url, test_payload, timeout=5)
        if success:
            print("Webhook连接测试成功！")
        else:
            print("Webhook连接测试失败，请检查URL和网络")
        return success


def test_webhook_url(url: str) -> bool:
    """
    独立测试函数，用于CLI测试Webhook

    Args:
        url: Webhook URL

    Returns:
        bool: 是否成功
    """
    pusher = WebhookPusher()
    return pusher.test_connection(url)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description="测试Webhook连接")
    parser.add_argument('--url', required=True, help='Webhook URL')
    args = parser.parse_args()

    success = test_webhook_url(args.url)
    sys.exit(0 if success else 1)