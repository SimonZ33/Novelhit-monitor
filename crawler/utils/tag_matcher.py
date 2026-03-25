import logging
import re
from .db import Database

logger = logging.getLogger(__name__)

class TagMatcher:
    _rules = None

    @classmethod
    def load_rules(cls):
        if cls._rules is None:
            try:
                raw_rules = Database.get_tag_rules()
                cls._rules = []
                for row in raw_rules:
                    # row is a dict: {"tag_name": ..., "keywords": ...}
                    tag_name = row.get("tag_name")
                    keywords = row.get("keywords")
                    # 预编译正则：使用 \b 边界匹配，避免 substring 误匹配
                    patterns = []
                    for k in (keywords or []):
                        # 转义特殊字符（如 18+），然后构建边界匹配
                        escaped = re.escape(k.lower())
                        patterns.append(re.compile(r'\b' + escaped + r'\b', re.IGNORECASE))
                    cls._rules.append({
                        "name": tag_name,
                        "patterns": patterns
                    })
                logger.info(f"Loaded {len(cls._rules)} tag mapping rules (regex boundary mode)")
                return True
            except Exception as e:
                logger.error(f"Failed to load tag rules: {e}", exc_info=True)
                cls._rules = []
                return False
        return True

    @classmethod
    def match(cls, text_content_list):
        """
        根据文本内容匹配标准Tag
        text_content_list: list of strings (e.g. [title, description, raw_tag1, raw_tag2])
        使用 \b 正则边界匹配，避免 'mc' 匹配 'romance' 等误匹配
        """
        if cls._rules is None:
            cls.load_rules()
        
        matched_tags = set()
        # 组合所有文本并转小写
        combined_text = " ".join([str(t) for t in text_content_list if t]).lower()
        
        for rule in cls._rules:
            for pattern in rule["patterns"]:
                if pattern.search(combined_text):
                    matched_tags.add(rule["name"])
                    break  # 命中一个规则的关键词即可
        
        return list(matched_tags)
