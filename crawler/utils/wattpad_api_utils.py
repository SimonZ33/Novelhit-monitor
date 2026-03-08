import aiohttp
import re
import logging
import asyncio

logger = logging.getLogger(__name__)

class WattpadAPIUtils:
    """Wattpad 内部 API 工具类 - 支持同步与异步调用"""
    
    BASE_APIV3_URL = "https://www.wattpad.com/api/v3/"
    DEFAULT_HEADERS = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
        'Accept': 'application/json'
    }
    
    @staticmethod
    def extract_story_id(url):
        """从 URL 中提取 story_id"""
        # 匹配格式: wattpad.com/story/12345678 或 wattpad.com/12345678-title
        match = re.search(r'story/(\d+)', url) or re.search(r'/(\d{5,})-', url)
        if match:
            return match.group(1)
        return None

    @classmethod
    async def fetch_story_info_async(cls, session, story_id):
        """异步调用 API 获取小说详细信息"""
        try:
            fields = "id,title,description,cover,modifyDate,voteCount,readCount,commentCount,url,completed,numParts,user(name,username,avatar),tags,categories,rating,rankings"
            url = f"{cls.BASE_APIV3_URL}stories/{story_id}?fields={fields}"
            
            async with session.get(url, headers=cls.DEFAULT_HEADERS, timeout=10) as response:
                if response.status != 200:
                    return None
                data = await response.json()
                
                if 'title' not in data:
                    logger.error(f"API 返回数据格式错误: {data}")
                    return None
                    
                return data
        except Exception as e:
            logger.debug(f"异步调用 Wattpad API 失败 [story_id={story_id}]: {e}")
            return None

    @classmethod
    async def fetch_related_stories_async(cls, session, story_id):
        """异步获取相关推荐小说"""
        try:
            fields = "id,title,url,cover,user,readCount,numParts,completed,tags"
            url = f"{cls.BASE_APIV3_URL}stories/{story_id}/recommendations?limit=5&fields={fields}"
            
            async with session.get(url, headers=cls.DEFAULT_HEADERS, timeout=10) as response:
                if response.status != 200:
                    return []
                data = await response.json()
                
                if isinstance(data, list):
                    return data
                elif isinstance(data, dict):
                    return data.get('stories', [])
                
                return []
        except Exception as e:
            logger.debug(f"异步获取推荐失败 [story_id={story_id}]: {e}")
            return []
