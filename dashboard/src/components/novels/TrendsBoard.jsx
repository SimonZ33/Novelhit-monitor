'use client';

import React from 'react';
import Link from 'next/link';
import Image from 'next/image';
import { formatNumber, formatRating } from '@/utils/formatters';
import { t } from '@/utils/locales';
import { useLanguage } from '../../context/LanguageContext';

import Sparkline, { calculateAmazonWeight } from './Sparkline';

/**
 * 趋势排行榜 - List 视图
 */
export default function TrendsBoard({ books, platform, isLoading, trendType }) {
    const { language } = useLanguage();

    if (isLoading) {
        return (
            <div className="trends-board-loading" style={{ padding: '40px', textAlign: 'center', color: 'var(--text-muted)' }}>
                <div className="loading-spinner" style={{ margin: '0 auto 16px' }}></div>
                {t('common.loading', language)}
            </div>
        );
    }

    if (!books || books.length === 0) {
        return (
            <div className="trends-board-empty" style={{ padding: '60px 20px', textAlign: 'center', background: 'var(--bg-card)', borderRadius: 'var(--radius-lg)' }}>
                <div style={{ fontSize: '3rem', opacity: 0.2, marginBottom: '16px' }}>📉</div>
                <h3 style={{ fontSize: '1.2rem', color: 'var(--text-primary)', marginBottom: '8px' }}>
                    {t('sections.noRecommendations', language)}
                </h3>
                <p style={{ color: 'var(--text-muted)' }}>No trending data available for the current filters.</p>
            </div>
        );
    }

    const isAmazon = platform === 'amazon';

    return (
        <div className="trends-board-container" style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {books.slice(0, 20).map((novel, index) => {
                const history = novel.history || [];
                const isNew = history.length < 2;
                
                // --- 实时计算趋势 (修复文字与曲线不一致的问题) ---
                let rate = novel.trendRate || 0;
                if (!isNew) {
                    const first = parseFloat(history[0].reads || history[0].rating || 0);
                    const last = parseFloat(history[history.length - 1].reads || history[history.length - 1].rating || 0);
                    if (first > 0 && last > 0) {
                        rate = ((last - first) / first) * 100;
                    }
                }
                
                const displayRate = (Math.abs(rate)).toFixed(1);
                
                // 状态判定优先级：新入库 > 上升 > 下降 > 持平
                const isStable = !isNew && Math.abs(rate) < 0.001;
                const isRise = !isNew && rate > 0.001;
                const isFall = !isNew && rate < -0.001;
                
                // 视觉配色: 涨红 跌绿 (修正 NEW 与 Rise 的色彩一致性)
                let badgeColor = isRise ? '#ef4444' : (isFall ? '#10b981' : '#94a3b8');
                let badgeBg = isRise ? 'rgba(239, 68, 68, 0.15)' : (isFall ? 'rgba(16, 185, 129, 0.15)' : 'rgba(255, 255, 255, 0.05)');
                let badgeBorder = isRise ? 'rgba(239, 68, 68, 0.2)' : (isFall ? 'rgba(16, 185, 129, 0.2)' : 'var(--border-glass)');

                if (isNew) {
                    badgeColor = '#ef4444'; // Red for NEW
                    badgeBg = 'rgba(239, 68, 68, 0.15)';
                    badgeBorder = 'rgba(239, 68, 68, 0.2)';
                }
                
                // 排名样式
                let rankStyle = { color: 'var(--text-muted)' };
                if (index === 0) rankStyle = { color: '#fbbf24', textShadow: '0 0 10px rgba(251,191,36,0.3)' }; // 金
                else if (index === 1) rankStyle = { color: '#94a3b8', textShadow: '0 0 10px rgba(148,163,184,0.3)' }; // 银
                else if (index === 2) rankStyle = { color: '#b45309', textShadow: '0 0 10px rgba(180,83,9,0.3)' }; // 铜

                const amazonWeight = isAmazon ? calculateAmazonWeight(novel.rating, novel.reviews) : null;

                return (
                    <Link href={`/novels/${novel.id}`} key={novel.id} className="trend-list-item" style={{
                        display: 'flex',
                        alignItems: 'center',
                        padding: '12px 20px',
                        background: 'var(--bg-card)',
                        border: '1px solid var(--border-glass)',
                        borderRadius: 'var(--radius-md)',
                        gap: '24px',
                        transition: 'all 0.2s ease',
                    }}>
                        {/* 排名 */}
                        <div className="trend-rank" style={{ fontSize: '1.5rem', fontWeight: '800', width: '32px', textAlign: 'center', fontFamily: '"Fira Code", monospace', ...rankStyle }}>
                            {index + 1}
                        </div>

                        {/* 封面 */}
                        <div className="trend-cover" style={{ position: 'relative', width: '48px', height: '64px', borderRadius: '4px', overflow: 'hidden', flexShrink: 0 }}>
                            {novel.cover ? (
                                <Image src={novel.cover} alt={novel.title} fill style={{ objectFit: 'cover' }} unoptimized />
                            ) : (
                                <div style={{ width: '100%', height: '100%', background: 'linear-gradient(45deg, #1e293b, #0f172a)' }}></div>
                            )}
                        </div>

                        {/* 书名与基础信息 */}
                        <div className="trend-info" style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: '4px' }}>
                            <h3 style={{ fontSize: '1rem', fontWeight: 'bold', color: 'var(--text-primary)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                                {novel.title}
                            </h3>
                            <div style={{ display: 'flex', gap: '16px', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                                {isAmazon ? (
                                    <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                                        <span style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                                            <svg viewBox="0 0 24 24" width="12" height="12" fill="currentColor" style={{ color: '#ffb400' }}><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
                                            <span style={{ color: 'var(--text-secondary)', fontWeight: '600' }}>{formatRating(novel.rating)}</span>
                                            <span style={{ fontSize: '0.75rem' }}>({formatNumber(novel.reviews || novel.review_count)} Reviews)</span>
                                        </span>
                                        <span style={{ width: '1px', height: '10px', background: 'var(--border-glass)' }}></span>
                                        <span style={{ 
                                            color: (isNew || rate > 0) ? '#ef4444' : (rate < 0 ? '#10b981' : '#60a5fa'), 
                                            fontSize: '0.75rem',
                                            fontWeight: '700',
                                            display: 'flex',
                                            alignItems: 'center',
                                            gap: '4px'
                                        }}>
                                            <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" style={{ opacity: 0.8 }}><path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>
                                            Weight: {amazonWeight}
                                        </span>
                                    </div>
                                ) : (
                                    <span style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                                        <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
                                        {formatNumber(novel.reads)} {t('common.reads', language)}
                                    </span>
                                )}
                            </div>
                        </div>

                        {/* 走势数据区 */}
                        <div className="trend-visuals" style={{ display: 'flex', alignItems: 'center', gap: '16px', flexShrink: 0 }}>
                            <div className="trend-sparkline" style={{ paddingRight: '12px' }}>
                                <Sparkline type={isNew ? 'stable' : (isRise ? 'rise' : (isFall ? 'fall' : 'stable'))} data={history} platform={platform} />
                            </div>
                            <div className={`trend-badge-pill ${isNew ? 'new' : (isRise ? 'rise' : (isFall ? 'fall' : 'stable'))}`} style={{
                                padding: '4px 10px',
                                borderRadius: '20px',
                                fontSize: '0.85rem',
                                fontWeight: '700',
                                fontFamily: '"Fira Code", monospace',
                                display: 'flex',
                                alignItems: 'center',
                                gap: '4px',
                                background: badgeBg,
                                color: badgeColor,
                                border: `1px solid ${badgeBorder}`,
                                minWidth: '100px',
                                justifyContent: 'center'
                            }}>
                                {isNew ? (
                                    <span style={{ fontSize: '1.1rem', lineHeight: 1 }}>↑</span>
                                ) : isStable ? (
                                    <span style={{ fontSize: '1.1rem', lineHeight: 1 }}>→</span>
                                ) : isRise ? (
                                    <span style={{ fontSize: '1.1rem', lineHeight: 1 }}>↑</span>
                                ) : (
                                    <span style={{ fontSize: '1.1rem', lineHeight: 1 }}>↓</span>
                                )}
                                <span style={{ marginLeft: '2px' }}>
                                    {isNew ? 'NEW' : (isStable ? '0.0%' : `${displayRate}%`)}
                                </span>
                            </div>
                        </div>
                    </Link>
                );
            })}
            
            <style dangerouslySetInnerHTML={{__html: `
                .trend-list-item:hover {
                    transform: translateY(-2px);
                    box-shadow: 0 8px 24px rgba(0,0,0,0.3);
                    border-color: rgba(255,255,255,0.1);
                    background: var(--bg-card-hover);
                }
            `}} />
        </div>
    );
}
