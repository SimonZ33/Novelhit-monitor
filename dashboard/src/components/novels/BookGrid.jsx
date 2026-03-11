'use client';

import React from 'react'
import Link from 'next/link'
import Image from 'next/image'
import { formatNumber, formatRating } from '@/utils/formatters'
import { t } from '@/utils/locales'
import { useLanguage } from '../../context/LanguageContext'
import { getGradientStyle } from '@/utils/design'

/**
 * 判断封面 URL 是否有效
 */
function isValidCover(url) {
    if (!url) return false;
    const lowerUrl = url.toLowerCase();
    if (lowerUrl.includes('placeholder')) return false;
    if (lowerUrl.includes('nocover')) return false;
    if (lowerUrl.includes('no-cover')) return false;
    if (lowerUrl.includes('default')) return false;
    if (url.startsWith('data:')) return false;
    return true;
}

/**
 * 通用书籍网格组件
 * Vercel best practice: 使用 Next.js Image 优化图片加载
 * @param {string} title - 区块标题
 * @param {React.ReactNode} icon - 标题图标
 * @param {Array} books - 书籍数据数组
 * @param {string} emptyMessage - 空状态提示文字
 */
export default function BookGrid({ title, icon, books, emptyMessage }) {
    const { language } = useLanguage();
    const displayEmptyMessage = emptyMessage || t('sections.noData', language);

    if (!books || books.length === 0) {
        return (
            <div className="detail-section">
                <h2 className="section-title">
                    {icon}
                    {title}
                </h2>
                <div className="empty-state" style={{ padding: '2rem', textAlign: 'center', color: 'var(--text-muted)' }}>
                    {displayEmptyMessage}
                </div>
            </div>
        )
    }

    return (
        <div className="detail-section">
            <h2 className="section-title">
                {icon}
                {title}
            </h2>
            <div className="recommendations-grid">
                {books.map((book) => (
                    <RecItem key={book.id} book={book} language={language} />
                ))}
            </div>
        </div>
    )
}

function RecItem({ book, language }) {
    if (!book) return null;

    return (
        <div 
            className="rec-card" 
            onClick={() => window.location.href = `/novels/${book.id}`} 
            style={{ cursor: 'pointer' }}
        >
            <div className="rec-cover-mini">
                <Image 
                    src={book.cover} 
                    alt={book.title} 
                    className="rec-cover"
                    width={100}
                    height={140}
                    unoptimized={true}
                />
            </div>
            <div className="novel-info" style={{ padding: '8px 0' }}>
                <h3 className="novel-title" style={{ fontSize: '0.8rem', marginBottom: '8px' }}>{book.title}</h3>
                
                <div className="novel-stats-grid">
                    <div className="stats-group primary">
                        <div className="novel-stat stat-reads" title="Reads">
                            <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                                <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/>
                            </svg>
                            {formatNumber(book.reads)}
                        </div>
                    </div>

                    <div className="stats-divider" />

                    <div className="stats-group secondary">
                        <div className="novel-stat stat-rating" title="Rating">
                            <svg viewBox="0 0 24 24" width="12" height="12" fill="currentColor" stroke="none">
                                <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>
                            </svg>
                            {formatRating(book.rating)}
                        </div>
                    </div>
                </div>
            </div>
        </div>
    );
}

// 预定义的图标组件供外部使用
export const GridIcon = () => (
    <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <rect x="3" y="3" width="7" height="7"></rect>
        <rect x="14" y="3" width="7" height="7"></rect>
        <rect x="14" y="14" width="7" height="7"></rect>
        <rect x="3" y="14" width="7" height="7"></rect>
    </svg>
)

export const BookIcon = () => (
    <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"></path>
        <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"></path>
    </svg>
)
