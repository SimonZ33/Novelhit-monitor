'use client';

import React from 'react';
import Link from 'next/link';
import Image from 'next/image';
import { formatNumber, formatRating } from '@/utils/formatters';
import { t } from '@/utils/locales';
import { useLanguage } from '../../context/LanguageContext';
import Sparkline from './Sparkline';

/**
 * 趋势排行榜 - List 视图 (现代化重构版)
 */
export default function TrendsBoard({ books, platform, isLoading, trendType }) {
    const { language } = useLanguage();

    if (isLoading) {
        return (
            <div className="trends-board-loading" style={{ padding: '80px 0', textAlign: 'center' }}>
                <div className="loading-spinner" style={{ margin: '0 auto 20px' }}></div>
                <p style={{ color: 'var(--text-muted)' }}>{t('common.loading', language)}</p>
            </div>
        );
    }

    if (!books || books.length === 0) {
        return (
            <div className="trends-board-empty" style={{ padding: '80px 20px', textAlign: 'center', background: 'var(--bg-card)', borderRadius: 'var(--radius-lg)' }}>
                <div style={{ fontSize: '4rem', opacity: 0.2, marginBottom: '20px' }}>📉</div>
                <h3 style={{ fontSize: '1.25rem', color: 'var(--text-primary)', marginBottom: '10px' }}>
                    {t('sections.noRecommendations', language)}
                </h3>
                <p style={{ color: 'var(--text-muted)' }}>No trending data available for the current filters.</p>
            </div>
        );
    }

    return (
        <div className="trends-board-container">
            {books.slice(0, 20).map((novel, index) => {
                // 将当前最新数据作为一个点追加到历史记录中，确保走势图末尾与展示的增长率一致
                const currentPoint = {
                    reads: novel.reads,
                    rating: novel.rating,
                    review_count: novel.reviews,
                    scrapedAt: new Date().toISOString()
                };
                
                // 简单去重：如果 history 最后一个点的时间与现在非常接近，或者数值完全一致，可以考虑优化，
                // 但为了确保视觉连贯性，直接追加最新状态。
                const history = [...(novel.history || []), currentPoint];
                
                // --- 统一使用后端动态计算的趋势率 ---
                const rate = novel.trendRate || 0;
                // 判断是否为新书：
                // 1. 历史记录太少
                // 2. 增长率为后端赋予的极小初始值 (0.01)
                const isNew = history.length < 2 || (rate > 0.009 && rate < 0.011);
                
                // 视觉配色逻辑 (爆款监控：涨红跌绿)
                const isStable = Math.abs(rate) < 0.01 && !isNew;
                const isRise = rate > 0.01 || isNew;
                const isFall = rate < -0.01 && !isNew;

                const trendStatus = isRise ? 'rise' : (isFall ? 'fall' : 'stable');
                const rankClass = index < 3 ? `top-${index + 1}` : '';
                
                // 排名变动逻辑
                const rankDiff = novel.rankDiff || 0;
                const isRankNew = !novel.rankDiff && novel.trendRate > 0;

                return (
                    <Link href={`/novels/${novel.id}`} key={novel.id} className={`trend-list-item ${rankClass}`}>
                        {/* 排名 */}
                        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                            <div className={`trend-rank ${rankClass}`}>
                                {index + 1}
                            </div>
                            {isRankNew ? (
                                <div className="rank-change-indicator new">NEW</div>
                            ) : rankDiff !== 0 && (
                                <div className={`rank-change-indicator ${rankDiff > 0 ? 'up' : 'down'}`}>
                                    {rankDiff > 0 ? '↑' : '↓'}{Math.abs(rankDiff)}
                                </div>
                            )}
                        </div>

                        {/* 封面 */}
                        <div className="trend-cover">
                            {novel.cover ? (
                                <Image src={novel.cover} alt={novel.title} fill style={{ objectFit: 'cover' }} unoptimized />
                            ) : (
                                <div style={{ width: '100%', height: '100%', background: 'linear-gradient(45deg, var(--bg-body), var(--bg-input))' }}></div>
                            )}
                        </div>

                        {/* 书名与基础信息 */}
                        <div className="trend-info">
                            <h3 className="trend-title">{novel.title}</h3>
                            <div className="trend-meta-row">
                                <span style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                                    {platform === 'amazon' ? (
                                        <>
                                            <span style={{ color: '#ffb400' }}>★</span>
                                            <span style={{ color: 'var(--text-secondary)', fontWeight: '600' }}>{formatRating(novel.rating)}</span>
                                            <span style={{ opacity: 0.6 }}>({formatNumber(novel.reviews || novel.review_count)})</span>
                                            {novel.reviewsDiff > 0 && (
                                                <span className="trend-diff-highlight">+{formatNumber(novel.reviewsDiff)} New</span>
                                            )}
                                        </>
                                    ) : (
                                        <>
                                            <span style={{ opacity: 0.7 }}>👁</span>
                                            {formatNumber(novel.reads)} {t('common.reads', language)}
                                            {novel.readsDiff > 0 && (
                                                <span className="trend-diff-highlight">+{formatNumber(novel.readsDiff)}</span>
                                            )}
                                        </>
                                    )}
                                </span>
                                {novel.author && novel.author !== 'Unknown' && (
                                    <span style={{ opacity: 0.6 }}>· {novel.author}</span>
                                )}
                            </div>
                        </div>

                        {/* 走势数据区 */}
                        <div className="trend-visuals">
                            <div className="trend-sparkline-container">
                                <Sparkline type={trendStatus} data={history} platform={platform} />
                            </div>
                            
                            <div className={`trend-badge-pill-large ${trendStatus}`}>
                                {isStable ? '→' : (isRise ? '↑' : '↓')}
                                <span>
                                    {isNew ? 'NEW' : `${Math.abs(rate).toFixed(1)}%`}
                                </span>
                            </div>
                        </div>
                    </Link>
                );
            })}
        </div>
    );
}
