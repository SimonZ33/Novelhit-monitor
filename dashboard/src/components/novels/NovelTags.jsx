'use client';

import { t } from '@/utils/locales'
import { useLanguage } from '../../context/LanguageContext'

/**
 * 完整标签展示组件 - Bento Grid 风格
 */
export default function NovelTags({ tags }) {
    const { language } = useLanguage();

    if (!tags || tags.length === 0) return null;

    return (
        <div className="detail-tags-full">
            <h3 className="tags-title">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ marginRight: '8px', verticalAlign: 'middle', opacity: 0.8 }}>
                    <path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/><line x1="7" y1="7" x2="7.01" y2="7"/>
                </svg>
                {t('common.tags', language)}
            </h3>
            <div className="tags-container">
                {tags.map((tag, index) => (
                    <span key={index} className="detail-tag">
                        #{tag}
                    </span>
                ))}
            </div>
        </div>
    )
}
