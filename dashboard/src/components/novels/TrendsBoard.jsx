'use client';

import React from 'react';
import Link from 'next/link';
import Image from 'next/image';
import { formatNumber, formatRating } from '@/utils/formatters';
import { t } from '@/utils/locales';
import { useLanguage } from '../../context/LanguageContext';

/**
 * 亚马逊星级权重计算公式 (Bayesian Smoothing & Review Weight)
 * Formula: log10(n+1) * [(n/(n+100)) * c + (100/(n+100)) * 4.2]
 */
const calculateAmazonWeight = (stars, reviews) => {
    const n = parseFloat(reviews || 0);
    const c = parseFloat(stars || 0);
    const a = 4.2; // 亚马逊平均基准星级
    if (n === 0) return 0;
    // 使用 Math.log10 控制评论数爆发带来的权重过载
    return (Math.log10(n + 1) * ((n / (n + 100)) * c + (100 / (n + 100)) * a)).toFixed(2);
};

/**
 * 迷你走势趋势线 (Sparkline)
 * 根据趋势的涨跌渲染一条美观的贝塞尔曲线
 */
/**
 * 真实数据驱动的趋势曲线 (Data-Driven Sparkline)
 * 根据传入的历史数据序列渲染平滑曲线
 */
const Sparkline = ({ data = [], type, platform }) => {
    const isRise = type === 'rise';
    const color = isRise ? '#ef4444' : '#10b981';
    const fillGrad = isRise ? 'url(#gradRise)' : 'url(#gradFall)';

    if (!data || data.length < 2) {
        return (
            <svg viewBox="0 0 120 40" className="sparkline" style={{ width: '80px', height: '30px' }} preserveAspectRatio="none">
                <line x1="0" y1="20" x2="120" y2="20" stroke="var(--text-muted)" strokeWidth="1" strokeDasharray="4" />
            </svg>
        );
    }

    // 针对平台选择不同的归一化指标
    let values = [];
    if (platform === 'amazon') {
        // 亚马逊绘制权重轨迹 - 兼容 history 对象 (review_count) 与 formatted 对象 (reviews)
        values = data.map(d => parseFloat(calculateAmazonWeight(d.rating, d.reviews || d.review_count)));
    } else {
        values = data.map(d => parseFloat(d.reads || d.rating || 0));
    }

    const min = Math.min(...values);
    const max = Math.max(...values);
    const range = max - min || 1;
    
    // 映射点 (x: 0-120, y: 35-5 留白)
    const points = values.map((v, i) => ({
        x: (i / (values.length - 1)) * 120,
        y: range === 0 ? 20 : (35 - ((v - min) / range) * 30)
    }));

    // 构建贝塞尔平滑路径
    let pathD = `M ${points[0].x} ${points[0].y}`;
    for (let i = 0; i < points.length - 1; i++) {
        const p0 = points[i];
        const p1 = points[i + 1];
        const cpX = (p0.x + p1.x) / 2;
        pathD += ` Q ${cpX} ${p0.y}, ${p1.x} ${p1.y}`;
    }

    return (
        <svg viewBox="0 0 120 40" className="sparkline" style={{ width: '80px', height: '30px' }} preserveAspectRatio="none">
            <defs>
                <linearGradient id="gradRise" x1="0" x2="0" y1="0" y2="1">
                    <stop offset="0%" stopColor="#ef4444" stopOpacity="0.3" />
                    <stop offset="100%" stopColor="#ef4444" stopOpacity="0" />
                </linearGradient>
                <linearGradient id="gradFall" x1="0" x2="0" y1="0" y2="1">
                    <stop offset="0%" stopColor="#10b981" stopOpacity="0.3" />
                    <stop offset="100%" stopColor="#10b981" stopOpacity="0" />
                </linearGradient>
            </defs>
            <path d={`${pathD} L 120 40 L 0 40 Z`} fill={fillGrad} stroke="none" />
            <path d={pathD} fill="none" stroke={color} strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
    );
};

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
                // 确保趋势判定匹配，或者兼容后端返回的真实数据
                const rate = novel.trendRate || 0;
                // 如果数据未被计算，给一个默认的正负符号（仅做UI回退）
                const displayRate = (Math.abs(rate) * 100).toFixed(1);
                
                // 强制根据趋势类型判定颜色（rise = 红色上升，fall = 绿色下降）
                const isRise = rate >= 0;
                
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
                                            color: '#60a5fa', 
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
                                        {formatNumber(novel.reads)} Reads
                                    </span>
                                )}
                            </div>
                        </div>

                        {/* 走势数据区 */}
                        <div className="trend-visuals" style={{ display: 'flex', alignItems: 'center', gap: '16px', flexShrink: 0 }}>
                            <div className="trend-sparkline" style={{ paddingRight: '12px' }}>
                                <Sparkline type={isRise ? 'rise' : 'fall'} data={novel.history || []} platform={platform} />
                            </div>
                            <div className={`trend-badge-pill ${isRise ? 'rise' : 'fall'}`} style={{
                                padding: '4px 10px',
                                borderRadius: '20px',
                                fontSize: '0.85rem',
                                fontWeight: '700',
                                fontFamily: '"Fira Code", monospace',
                                display: 'flex',
                                alignItems: 'center',
                                gap: '4px',
                                background: isRise ? 'rgba(239, 68, 68, 0.15)' : 'rgba(16, 185, 129, 0.15)',
                                color: isRise ? '#f87171' : '#34d399',
                                border: `1px solid ${isRise ? 'rgba(239, 68, 68, 0.2)' : 'rgba(16, 185, 129, 0.2)'}`,
                                minWidth: '100px',
                                justifyContent: 'center'
                            }}>
                                {isRise ? (
                                    <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
                                        <polyline points="23 6 13.5 15.5 8.5 10.5 1 18"></polyline>
                                        <polyline points="17 6 23 6 23 12"></polyline>
                                    </svg>
                                ) : (
                                    <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
                                        <polyline points="23 18 13.5 8.5 8.5 13.5 1 6"></polyline>
                                        <polyline points="17 18 23 18 23 12"></polyline>
                                    </svg>
                                )}
                                {isRise ? '上升' : '下降'} {displayRate}%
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
