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
            <h3 className="tags-title">🏷️ {t('common.tags', language)}</h3>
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
