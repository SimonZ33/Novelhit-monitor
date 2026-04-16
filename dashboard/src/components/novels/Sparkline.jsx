'use client';

import React from 'react';

/**
 * 亚马逊星级权重计算公式 (Bayesian Smoothing & Review Weight)
 * Formula: log10(n+1) * [(n/(n+100)) * c + (100/(n+100)) * 4.2]
 * 同步后端 lib/data.js 中的计算逻辑，确保趋势曲线与增长率匹配
 */
export const calculateAmazonWeight = (stars, reviews) => {
    const n = parseFloat(reviews || 0);
    // 关键修复：如果星级为 0 (抓取缺失)，使用基准值 4.2，避免权重暴跌导致曲线向下
    const c = parseFloat(stars || 0) || 4.2;
    const a = 4.2; // 亚马逊平均基准星级
    // 注意：即便 n 为 0，也应返回平滑后的基准值，否则曲线会从 0 突跳
    return (Math.log10(n + 1) * ((n / (n + 100)) * c + (100 / (n + 100)) * a));
};

/**
 * 趋势曲线 (智能颜色感知版: 国际标准 涨绿跌红)
 */
const Sparkline = ({ data = [], type, platform, width = 80, height = 30 }) => {
    const generatedId = React.useId();
    const fillGradId = `grad-${generatedId.replace(/:/g, '')}`;
    
    // 1. 提取并准备数据 (现在后端已统一处理权重，直接取 reads/rating 即可，或者更通用的数值)
    // 适配 TrendsBoard 传入的 history 对象结构
    const values = data.map(d => {
        let v;
        if (platform === 'amazon') {
            // 重要：Amazon 必须使用权重公式，否则单纯 Rating 走势可能与增长率（包含评论增长）相反
            v = calculateAmazonWeight(d.rating, d.review_count || d.reviews);
        } else {
            v = d.reads || 0;
        }
        return isNaN(v) ? 0 : parseFloat(v);
    });

    // 2. 智能颜色倾向识别 (改为爆款监控逻辑：涨红跌绿)
    const getEffectiveColor = () => {
        const riseColor = '#ef4444'; // 涨红 (Hot/Rising)
        const fallColor = '#10b981'; // 跌绿 (Cooling/Stable)
        const neutralColor = '#94a3b8'; // 持平灰

        if (type === 'rise') return riseColor;
        if (type === 'fall') return fallColor;

        if (values.length < 2) return neutralColor;
        const first = values[0];
        const last = values[values.length - 1];
        if (last > first) return riseColor;
        if (last < first) return fallColor;
        return neutralColor;
    };

    const color = getEffectiveColor();

    // 3. 边界情况渲染
    if (!data || data.length === 0) {
        return (
            <svg viewBox="0 0 120 40" className="sparkline" style={{ width: `${width}px`, height: `${height}px` }} preserveAspectRatio="none">
                <line x1="0" y1="20" x2="120" y2="20" stroke="rgba(255,255,255,0.1)" strokeWidth="1.5" strokeDasharray="4" />
            </svg>
        );
    }

    if (values.length === 1) {
        return (
            <svg viewBox="0 0 120 40" className="sparkline" style={{ width: `${width}px`, height: `${height}px` }}>
                <circle cx="60" cy="20" r="4" fill={color} opacity="0.6" />
                <circle cx="60" cy="20" r="2.5" fill={color} />
            </svg>
        );
    }

    // 4. 正常曲线绘制逻辑
    const min = Math.min(...values);
    const max = Math.max(...values);
    const range = max - min;
    const points = values.map((v, i) => ({
        x: (i / (values.length - 1)) * 120,
        y: range === 0 ? 20 : (35 - ((v - min) / range) * 30)
    }));

    let pathD = `M ${points[0].x} ${points[0].y}`;
    if (points.length === 2) {
        pathD += ` L ${points[1].x} ${points[1].y}`;
    } else {
        for (let i = 0; i < points.length - 1; i++) {
            const p0 = points[i];
            const p1 = points[i + 1];
            const cpX = (p0.x + p1.x) / 2;
            pathD += ` C ${cpX} ${p0.y}, ${cpX} ${p1.y}, ${p1.x} ${p1.y}`;
        }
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
