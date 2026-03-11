'use client';

import { t } from '@/utils/locales'
import { useLanguage } from '../../context/LanguageContext'

/**
 * 小说简介区块 - 参考 Demo 设计
 */
export default function NovelSynopsis({ novel }) {
    const { language } = useLanguage();

    return (
        <div className="demo-synopsis-card">
            {/* 小说简介标题 */}
            <h2 className="demo-section-title">
                <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ opacity: 0.8 }}>
                    <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>
                </svg>
                {t('sections.synopsis', language)}
            </h2>

            {/* 简介内容 */}
            <div className="demo-synopsis-content">
                <p className="detail-synopsis">
                    {novel.synopsis || t('sections.noSynopsis', language)}
                </p>
            </div>

        </div>
    )
}

