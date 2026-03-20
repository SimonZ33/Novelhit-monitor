'use client';

import React from 'react';

/**
 * 亚马逊星级权重计算公式 (Bayesian Smoothing & Review Weight)
 * Formula: log10(n+1) * [(n/(n+100)) * c + (100/(n+100)) * 4.2]
 */
export const calculateAmazonWeight = (stars, reviews) => {
    const n = parseFloat(reviews || 0);
    const c = parseFloat(stars || 0);
    const a = 4.2; // 亚马逊平均基准星级
    if (n === 0) return 0;
    // 使用 Math.log10 控制评论数爆发带来的权重过载
    return (Math.log10(n + 1) * ((n / (n + 100)) * c + (100 / (n + 100)) * a)).toFixed(2);
};

/**
 * 真实数据驱动的趋势曲线 (Data-Driven Sparkline)
 * 根据传入的历史数据序列渲染平滑曲线
 */
const Sparkline = ({ data = [], type, platform, width = 80, height = 30 }) => {
    const generatedId = React.useId();
    const fillGradId = `grad-${generatedId.replace(/:/g, '')}`;
    const isRise = type === 'rise' || type === undefined && (data.length < 2 || (data[data.length-1].reads || 0) >= (data[0].reads || 0));
    const color = isRise ? '#ef4444' : '#10b981';
    
    if (!data || data.length < 2) {
        return (
            <svg viewBox="0 0 120 40" className="sparkline" style={{ width: `${width}px`, height: `${height}px` }} preserveAspectRatio="none">
                <line x1="0" y1="20" x2="120" y2="20" stroke="rgba(255,255,255,0.1)" strokeWidth="1" strokeDasharray="4" />
            </svg>
        );
    }

    // 针对平台选择不同的归一化指标
    let values = [];
    if (platform === 'amazon') {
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
        <svg viewBox="0 0 120 40" className="sparkline" style={{ width: `${width}px`, height: `${height}px` }} preserveAspectRatio="none">
            <defs>
                <linearGradient id={fillGradId} x1="0" x2="0" y1="0" y2="1">
                    <stop offset="0%" stopColor={color} stopOpacity="0.3" />
                    <stop offset="100%" stopColor={color} stopOpacity="0" />
                </linearGradient>
            </defs>
            <path d={`${pathD} L 120 40 L 0 40 Z`} fill={`url(#${fillGradId})`} stroke="none" />
            <path d={pathD} fill="none" stroke={color} strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
    );
};

export default Sparkline;
