import React, { useState } from 'react'
import Image from 'next/image'
import { formatNumber, formatRating } from '@/utils/formatters'
import { t } from '@/utils/locales'
import { useLanguage } from '../../context/LanguageContext'
import Icons from '@/utils/icons'
import { getGradientStyle } from '@/utils/design'
import Sparkline from './Sparkline'

import { isValidCover } from '@/utils/validators'

/**
 * 小说详情页头部
 */
export default function NovelHeader({ novel }) {
    const { language } = useLanguage();
    const [imgLoaded, setImgLoaded] = useState(false);
    const [imgError, setImgError] = useState(false);

    const coverUrl = novel.cover;
    const isCoverValid = isValidCover(coverUrl) && !imgError;
    const gradientStyle = getGradientStyle(novel.title);

    // 计算趋势增长率 (最近 vs 最早)
    const calculateTrend = () => {
        if (!novel.history || novel.history.length < 2) return null;
        
        const first = parseFloat(novel.history[0].reads || novel.history[0].rating || 0);
        const last = parseFloat(novel.history[novel.history.length - 1].reads || novel.history[novel.history.length - 1].rating || 0);
        
        if (isNaN(first) || isNaN(last)) return null;
        if (first === 0) return last > 0 ? 'NEW' : '0.0';
        
        const rate = (last - first) / first * 100;
        return isFinite(rate) ? rate.toFixed(1) : '999+';
    };

    const trendRate = calculateTrend();

    return (
        <div className="detail-header">
            <div className="detail-left-col">
                <div className="detail-cover-wrapper" style={{ ...gradientStyle, aspectRatio: '2/3', backgroundSize: 'cover' }}>
                    {!isCoverValid && (
                        <div className="fallback-card-content">
                            <span className="fallback-title-styled">{novel.title}</span>
                        </div>
                    )}

                    {coverUrl && (
                        <Image
                            src={coverUrl}
                            alt={novel.title}
                            className={`detail-cover ${imgLoaded ? 'loaded' : 'loading'}`}
                            fill
                            sizes="240px"
                            priority={true}
                            style={{ objectFit: 'cover' }}
                            onLoad={() => setImgLoaded(true)}
                            onError={() => {
                                setImgError(true);
                                setImgLoaded(false);
                            }}
                            unoptimized={true}
                        />
                    )}
                </div>

                <div className="detail-aside-actions">
                    <a href={novel.url} target="_blank" rel="noopener noreferrer" className="btn btn-demo-primary btn-aside">
                        <Icons.play size={18} fill="currentColor" /> {t('actions.readNow', language)}
                    </a>
                    <button
                        className="btn btn-demo-secondary btn-aside"
                        onClick={() => alert(t('common.comingSoon', language))}
                    >
                        <Icons.heart size={18} /> {t('actions.favorite', language)}
                    </button>
                </div>
            </div>

            <div className="detail-info">
                <h1 className="detail-title font-heading-pro">{novel.title}</h1>
                
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', marginBottom: 'var(--spacing-md)' }}>
                    <div className="detail-author-badge" style={{ marginBottom: 0 }}>
                        <div className="author-icon-wrapper">
                            <Icons.user size={14} />
                        </div>
                        <span className="author-label">{t('stats.author', language)}:</span>
                        <span className="author-name">{novel.author}</span>
                    </div>

                    {novel.category && (
                        <div className="detail-author-badge" style={{ marginBottom: 0, background: 'rgba(255,255,255,0.05)', border: '1px solid var(--border-glass)' }}>
                            <div className="author-icon-wrapper" style={{ background: 'var(--accent-primary)' }}>
                                <Icons.grid size={14} />
                            </div>
                            <span className="author-label">{t('stats.category', language)}:</span>
                            <span className="author-name">{t(`categories.${novel.category}`, language) || novel.category}</span>
                        </div>
                    )}
                </div>

                {/* 统计数据行 - 纵向排列 (数值在上，标签在下) */}
                <div className="demo-stats-row font-stats">
                    <div className="demo-stat">
                        <div className="demo-stat-value">{novel.reads ? formatNumber(novel.reads) : '--'}</div>
                        <div className="demo-stat-label">{t('stats.reads', language)}</div>
                    </div>
                    <div className="demo-stat">
                        <div className="demo-stat-value">{novel.chapters ? novel.chapters : '--'}</div>
                        <div className="demo-stat-label">{t('stats.chapters', language)}</div>
                    </div>
                    <div className="demo-stat">
                        <div className="demo-stat-value">{novel.rating ? formatRating(novel.rating) : '--'}</div>
                        <div className="demo-stat-label">{t('stats.rating', language)}</div>
                    </div>
                    <div className="demo-stat">
                        <div className="demo-stat-value">{(novel.reviews || novel.review_count) ? formatNumber(novel.reviews || novel.review_count) : '--'}</div>
                        <div className="demo-stat-label">{t('stats.reviews', language)}</div>
                    </div>
                    {novel.wordCount > 0 && (
                        <div className="demo-stat">
                            <div className="demo-stat-value">{formatNumber(novel.wordCount)}</div>
                            <div className="demo-stat-label">{t('stats.words', language)}</div>
                        </div>
                    )}
                    <div className="demo-stat">
                        <div className="demo-stat-value">{formatNumber(novel.votes)}</div>
                        <div className="demo-stat-label">{t('stats.votes', language)}</div>
                    </div>
                </div>

                {/* 趋势图展示区 */}
                {novel.history && novel.history.length > 0 && (
                    <div className="demo-trend-area" style={{ 
                        marginTop: 'var(--spacing-md)',
                        padding: '12px 16px',
                        background: 'rgba(255,255,255,0.03)',
                        borderRadius: 'var(--radius-md)',
                        border: '1px solid var(--border-glass)',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: '24px'
                    }}>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                            <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '4px' }}>
                                <Icons.activity size={12} /> {t('stats.trend90d', language)}
                            </span>
                            {trendRate !== null && (
                                <span style={{ 
                                    fontSize: '0.9rem', 
                                    fontWeight: '700', 
                                    color: (trendRate === 'NEW' || parseFloat(trendRate) > 0) ? '#ef4444' : (parseFloat(trendRate) < 0 ? '#10b981' : '#94a3b8'),
                                    display: 'flex',
                                    alignItems: 'center',
                                    gap: '4px'
                                }}>
                                    {trendRate === 'NEW' ? '↑ NEW' : (
                                        <>
                                            {parseFloat(trendRate) > 0 ? '↑' : (parseFloat(trendRate) < 0 ? '↓' : '→')} {Math.abs(parseFloat(trendRate))}%
                                        </>
                                    )}
                                </span>
                            )}
                        </div>
                        <div style={{ flex: 1, height: '40px', maxWidth: '200px' }}>
                            <Sparkline data={novel.history} platform={novel.platform} width={200} height={40} />
                        </div>
                    </div>
                )}

                {/* 元数据行: 发布日期与出版商 */}
                <div className="demo-meta-row" style={{ marginTop: 'var(--spacing-md)', display: 'flex', flexWrap: 'wrap', gap: 'var(--spacing-md)' }}>
                    {novel.publishDate && (
                        <div className="demo-meta-item">
                            <div className="demo-meta-icon">
                                <Icons.calendar size={14} />
                            </div>
                            <span className="demo-meta-label">{t('stats.publishDate', language)}:</span>
                            <span className="demo-meta-value">{novel.publishDate}</span>
                        </div>
                    )}
                    {novel.publisher && (
                        <div className="demo-meta-item">
                            <div className="demo-meta-icon">
                                <Icons.building size={14} />
                            </div>
                            <span className="demo-meta-label">{t('stats.publisher', language)}:</span>
                            <span className="demo-meta-value" style={{ maxWidth: '250px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={novel.publisher}>
                                {novel.publisher}
                            </span>
                        </div>
                    )}
                </div>

                <div className="demo-meta-row" style={{ marginTop: 'var(--spacing-xs)', display: 'flex', flexWrap: 'wrap', gap: 'var(--spacing-md)' }}>
                    <div className="demo-meta-item">
                        <div className="demo-meta-icon">
                            <Icons.activity size={14} />
                        </div>
                        <span className="demo-meta-label">{t('stats.status', language)}:</span>
                        <span className={`demo-meta-value status-${novel.status?.toLowerCase()}`}>
                            {novel.status === 'Completed' ? t('filters.statusCompleted', language) :
                                novel.status === 'Ongoing' ? t('filters.statusOngoing', language) : (novel.status || t('filters.statusAll', language))}
                        </span>
                    </div>
                    <div className="demo-meta-item">
                        <div className="demo-meta-icon">
                            <Icons.globe size={14} />
                        </div>
                        <span className="demo-meta-label">{t('stats.platform', language)}:</span>
                        <span className="demo-meta-value">{t(`platforms.${novel.platform}`, language) || novel.platform}</span>
                    </div>
                </div>
            </div>
        </div>
    )
}

