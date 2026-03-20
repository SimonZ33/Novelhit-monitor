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
            <h3 className="tag-sidebar-title">
                <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ marginRight: '8px', verticalAlign: 'middle', opacity: 0.8 }}>
                    <path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/><line x1="7" y1="7" x2="7.01" y2="7"/>
                </svg>
                {t('sidebar.title', language)}
            </h3>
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
