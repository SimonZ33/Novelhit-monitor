import os
import requests
import json
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

class FeishuBot:
    """飞书机器人推送工具类"""
    
    def __init__(self, webhook_url=None):
        self.webhook_url = webhook_url or os.getenv('FEISHU_WEBHOOK_URL') or os.getenv('webhook_url')
        if not self.webhook_url:
            # 使用用户提供的默认 URL
            self.webhook_url = "https://open.feishu.cn/open-apis/bot/v2/hook/8eb3abb0-874d-4d4d-8c80-13ba08d70a90"
            
    def send_text(self, text):
        """发送纯文本消息"""
        payload = {
            "msg_type": "text",
            "content": {"text": text}
        }
        return self._send(payload)
        
    def send_card(self, card_content):
        """发送交互式卡片消息"""
        payload = {
            "msg_type": "interactive",
            "card": card_content
        }
        return self._send(payload)
        
    def _send(self, payload):
        if not self.webhook_url:
            logger.warning("未配置 FEISHU_WEBHOOK_URL，跳过推送")
            return False
            
        try:
            response = requests.post(
                self.webhook_url,
                data=json.dumps(payload),
                headers={"Content-Type": "application/json"},
                timeout=10
            )
            response.raise_for_status()
            result = response.json()
            if result.get("code") != 0:
                logger.error(f"飞书推送失败: {result}")
                return False
            return True
        except Exception as e:
            logger.error(f"飞书推送异常: {e}")
            return False

    @staticmethod
    def generate_summary_card(summary_data):
        """生成抓取汇总卡片"""
        # 根据状态选择标题颜色
        status = summary_data.get('status', 'success')
        header_template = "blue"
        if status == 'success':
            header_template = "green"
        elif status == 'error':
            header_template = "red"
            
        now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        card = {
            "config": {"wide_screen_mode": True},
            "header": {
                "title": {
                    "tag": "plain_text",
                    "content": f"🚀 Novelhit Monitor 抓取任务{ '完成' if status != 'error' else '异常'}"
                },
                "template": header_template
            },
            "elements": [
                {
                    "tag": "div",
                    "fields": [
                        {"is_short": True, "text": {"tag": "lark_md", "content": f"**时间:**\n{now_str}"}},
                        {"is_short": True, "text": {"tag": "lark_md", "content": f"**总书籍:**\n{summary_data.get('total_books', '未知')}"}}
                    ]
                },
                {
                    "tag": "div",
                    "fields": [
                        {"is_short": True, "text": {"tag": "lark_md", "content": f"**详情补全率:**\n{summary_data.get('completion_rate', '未知')}"}},
                        {"is_short": True, "text": {"tag": "lark_md", "content": f"**总时长:**\n{summary_data.get('duration', '未知')}"}}
                    ]
                },
                {"tag": "hr"},
                {
                    "tag": "div",
                    "text": {"tag": "lark_md", "content": "**各个平台状态:**"}
                }
            ]
        }
        
        # 添加平台列表
        platform_statuses = summary_data.get('platforms', {})
        status_text = ""
        for p, info in platform_statuses.items():
            status_emoji = "✅" if info.get('success') else "❌"
            count_val = info.get('count', 0)
            
            if count_val == "已更新":
                count_str = "已更新"
            else:
                count_str = f"{count_val} 本"
            
            status_text += f"{status_emoji} **{p}**: {count_str}\n"
        
        if status_text:
            card["elements"].append({
                "tag": "div",
                "text": {"tag": "lark_md", "content": status_text}
            })
            
        # 添加按钮
        card["elements"].append({"tag": "hr"})
        card["elements"].append({
            "tag": "action",
            "actions": [
                {
                    "tag": "button",
                    "text": {"tag": "plain_text", "content": "查看仪表盘"},
                    "type": "primary",
                    "url": "https://novelhit-monitor.vercel.app" # 这里的 URL 建议以后通过环境变量配置
                }
            ]
        })
        
        return card
