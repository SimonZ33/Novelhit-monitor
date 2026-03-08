'use client';

import { COMMON_TAGS } from '@/utils/constants';
import { t } from '@/utils/locales';
import { useLanguage } from '../../context/LanguageContext';

/**
 * 右侧 Tag 侧栏 - 21 个通用 Tag
 * 点击 Tag 跨全平台查询匹配书籍
 */
export default function TagSidebar({ activeTag, onTagSelect }) {
    const { language } = useLanguage();
    return (
        <aside className="tag-sidebar">
            <h3 className="tag-sidebar-title">🏷️ {t('sidebar.title', language)}</h3>
            <div className="tag-sidebar-list">
                {COMMON_TAGS.map((tag) => (
                    <button
                        key={tag.id}
                        className={`tag-sidebar-item ${activeTag === tag.id ? 'active' : ''}`}
                        onClick={() => onTagSelect(activeTag === tag.id ? null : tag.id)}
                    >
                        {t(`tags.${tag.name}`, language) || tag.name}
                    </button>
                ))}
            </div>
        </aside>
    );
}
