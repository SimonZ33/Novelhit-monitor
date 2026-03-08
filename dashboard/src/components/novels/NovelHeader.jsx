import React, { useState } from 'react'
import Image from 'next/image'
import { formatNumber, formatRating } from '@/utils/formatters'
import { t } from '@/utils/locales'
import { useLanguage } from '../../context/LanguageContext'
import Icons from '@/utils/icons'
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
 * 小说详情页头部
 */
export default function NovelHeader({ novel }) {
    const { language } = useLanguage();
    const [imgLoaded, setImgLoaded] = useState(false);
    const [imgError, setImgError] = useState(false);

    const coverUrl = novel.cover;
    const isCoverValid = isValidCover(coverUrl) && !imgError;
    const gradientStyle = getGradientStyle(novel.title);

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
                <h1 className="detail-title">{novel.title}</h1>
                <div className="detail-author-badge">
                    <div className="author-icon-wrapper">
                        <Icons.user size={14} />
                    </div>
                    <span className="author-label">{t('stats.author', language)}:</span>
                    <span className="author-name">{novel.author}</span>
                </div>

                {/* 统计数据行 - 纵向排列 (数值在上，标签在下) */}
                <div className="demo-stats-row">
                    {novel.platform !== 'amazon' && (
                        <>
                            <div className="demo-stat">
                                <div className="demo-stat-value">{formatNumber(novel.reads)}</div>
                                <div className="demo-stat-label">{t('stats.reads', language)}</div>
                            </div>
                            <div className="demo-stat">
                                <div className="demo-stat-value">{novel.chapters || '--'}</div>
                                <div className="demo-stat-label">{t('stats.chapters', language)}</div>
                            </div>
                        </>
                    )}
                    <div className="demo-stat">
                        <div className="demo-stat-value">{formatRating(novel.rating)}</div>
                        <div className="demo-stat-label">{t('stats.rating', language)}</div>
                    </div>
                    <div className="demo-stat">
                        <div className="demo-stat-value">{formatNumber(novel.reviews)}</div>
                        <div className="demo-stat-label">{t('stats.reviews', language)}</div>
                    </div>
                    {novel.platform !== 'amazon' && (
                        <div className="demo-stat">
                            <div className="demo-stat-value">{formatNumber(novel.votes)}</div>
                            <div className="demo-stat-label">{t('stats.votes', language)}</div>
                        </div>
                    )}
                </div>

                {/* 第一行元数据: 发布日期与出版商 */}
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
                    {novel.platform !== 'amazon' && (
                        <div className="demo-meta-item">
                            <div className="demo-meta-icon">
                                <Icons.activity size={14} />
                            </div>
                            <span className="demo-meta-label">{t('stats.status', language)}:</span>
                            <span className={`demo-meta-value status-${novel.status?.toLowerCase()}`}>
                                {novel.status === 'Completed' ? t('filters.statusCompleted', language) :
                                    novel.status === 'Ongoing' ? t('filters.statusOngoing', language) : novel.status}
                            </span>
                        </div>
                    )}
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

