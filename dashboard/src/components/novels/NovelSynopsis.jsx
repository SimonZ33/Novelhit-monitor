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
                <span className="section-icon"></span> {t('sections.synopsis', language)}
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

