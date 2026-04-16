'use client';

import React from 'react';
import Link from 'next/link'
import Image from 'next/image'
import { formatNumber, formatRating } from '@/utils/formatters'
import { t } from '@/utils/locales'
import { useLanguage } from '../../context/LanguageContext'
import { getGradientStyle } from '@/utils/design'
import { PLATFORMS } from '@/utils/constants'
import { isValidCover } from '@/utils/validators'


const Icons = {
  Author: () => (
    <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>
    </svg>
  ),
  Reads: () => (
    <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/>
    </svg>
  ),
  Comments: () => (
    <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
    </svg>
  ),
  Rating: () => (
    <svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor" stroke="none">
      <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>
    </svg>
  ),
  Chapters: () => (
    <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>
    </svg>
  ),
  Words: () => (
    <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10 9 9 9 8 9"/>
    </svg>
  )
};


/**
 * 小说卡片组件 - UI/UX Pro Max 增强版
 */
const NovelCard = React.memo(function NovelCard({ novel, index = 0 }) {
  const { language } = useLanguage();
  const [imgError, setImgError] = React.useState(false);
  const [imgLoaded, setImgLoaded] = React.useState(false);

  const coverUrl = novel.cover;
  const isCoverValid = isValidCover(coverUrl) && !imgError;
  const { background } = getGradientStyle(novel.title);

  // 判断是否显示排名徽章
  const categoryStr = String(novel.category || '').toLowerCase();
  const isRankingsCategory = categoryStr.includes('ranking') || 
                            categoryStr.includes('novel-ranking') ||
                            categoryStr.includes('genres-ranking') ||
                            categoryStr.includes('most read') || 
                            categoryStr.includes('most sold') || 
                            categoryStr.includes('most tipped') ||
                            categoryStr.includes('top 10') ||
                            categoryStr.includes('hottest');
  
  // 优先使用 rank_order (爬虫抓取的物理排名)
  // 如果是 Global 平台视图，则直接使用传入的 index + 1 (列表序号)
  const displayRank = (novel.platform === 'global')
    ? (index + 1)
    : ((novel.rank_order > 0) 
        ? novel.rank_order 
        : (isRankingsCategory && novel.external_id && !isNaN(novel.external_id) && Number(novel.external_id) <= 100 
            ? novel.external_id : null));

  const showRankBadge = (isRankingsCategory || novel.platform === 'global') && displayRank !== null && displayRank !== undefined;
  const sourcePlatform = novel.originPlatform || novel.platform;

  return (
    <Link
      href={`/novels/${novel.id}`}
      className="novel-card"
      style={{ '--card-index': index }}
    >
      <div
        className="card-header"
        style={{ background }}
      >
        {/* 如果没有封面，或者图片出错，显示标题作为插白 */}
        {!isCoverValid && (
          <div className="fallback-card-content">
            <span className="fallback-icon"></span>
            <span className="fallback-title-styled">{novel.title}</span>
          </div>
        )}

        {/* 仅在 URL 有效且未加载失败时渲染 Image */}
        {isCoverValid && coverUrl && (
          <Image
            src={coverUrl}
            alt={novel.title}
            className={`card-cover ${imgLoaded ? 'loaded' : 'loading'}`}
            width={200}
            height={280}
            sizes="(max-width: 768px) 140px, 200px"
            priority={index < 8}
            onLoad={() => setImgLoaded(true)}
            onError={() => {
              if (isValidCover(coverUrl)) {
                console.error(`Failed to load cover: ${coverUrl}`);
              }
              setImgError(true);
              setImgLoaded(false);
            }}
          />
        )}

        <div className="platform-badge" style={{ backgroundColor: 'rgba(0,0,0,0.6)' }}>
          {t(`platforms.${sourcePlatform}`, language) || sourcePlatform}
        </div>

        {/* 顶部左侧徽章 (排名) */}
        {showRankBadge && (
          <div className={`rank-badge ${Number(displayRank) <= 3 ? 'top-3' : ''}`}>
            {displayRank}
          </div>
        )}

        {/* --- Global Mode Specific Badge --- */}
        {novel.globalScore && (
          <div className="global-score-badge">
            <svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor">
              <path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/>
            </svg>
            {novel.globalScore}
            
            {/* 悬停展示得分构成 */}
            <div className="score-breakdown-tooltip">
              <div className="score-item"><span>排名分</span><span className="score-val">+{novel.rankScore}</span></div>
              <div className="score-item"><span>活跃趋势</span><span className="score-val">+{novel.trendScore}</span></div>
              <div className="score-item"><span>跨平台分</span><span className="score-val">+{novel.platformScore}</span></div>
              <div className="score-item total"><span>总计</span><span className="score-val">{novel.globalScore}</span></div>
            </div>
          </div>
        )}

        {(novel.status && novel.status !== 'Unknown' && novel.platform !== 'amazon') && (
          <div className={`status-badge ${novel.status === 'Completed' ? 'completed' : 'ongoing'}`}>
            {novel.status === 'Completed' ? t('filters.statusCompleted', language) : t('filters.statusOngoing', language)}
          </div>
        )}

      </div>

      <div className="novel-info">
        <div className="novel-title-row">
          <h3 className="novel-title">{novel.title}</h3>
        </div>
        
        <div className="novel-meta-row">
          {novel.author && novel.author !== 'Unknown' ? (
            <p className="novel-author">
              <Icons.Author /> {novel.author}
            </p>
          ) : <div style={{ flex: 1 }} />}

          {/* 动态趋势角标 - 提升至作者行对比展示 */}
          {novel.trendRate && novel.trendRate !== 0 ? (
            <div className={`trend-badge-pill ${novel.trendRate > 0 ? 'rise' : 'fall'}`}>
              {novel.trendRate > 0 ? (
                <svg viewBox="0 0 24 24" width="10" height="10" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
                  <polyline points="23 6 13.5 15.5 8.5 10.5 1 18"></polyline>
                  <polyline points="17 6 23 6 23 12"></polyline>
                </svg>
              ) : (
                <svg viewBox="0 0 24 24" width="10" height="10" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
                  <polyline points="23 18 13.5 8.5 8.5 13.5 1 6"></polyline>
                  <polyline points="17 18 23 18 23 12"></polyline>
                </svg>
              )}
              <span>
                {Math.abs(novel.trendRate - 0.01) < 0.001 ? 'NEW' : `${t('common.last7Days', language)} ${novel.trendRate.toFixed(1)}%`}
              </span>
            </div>
          ) : null}
        </div>

        {/* 跨平台来源标识 - 仅在 Global 模式或多平台时显示 */}
        {novel.platform === 'global' && novel.platformRanks && (
          <div className="platform-source-list">
            {novel.platformRanks.map((pr, i) => {
              const info = PLATFORMS[pr.p] || { shortName: '??', color: '#666' };
              return (
                <div 
                  key={i} 
                  className="platform-source-dot" 
                  style={{ backgroundColor: info.color }}
                  title={`${pr.p.toUpperCase()} Rank #${pr.r}`}
                >
                  {info.shortName}
                </div>
              );
            })}
          </div>
        )}

        <div className="novel-stats-grid">
          <div className="stats-group primary">
            <div className="novel-stat stat-reads" title="Reads">
              <Icons.Reads /> {formatNumber(novel.reads)}
              {novel.readsDiff > 0 && <span style={{ fontSize: '0.65rem', color: '#10b981', marginLeft: '2px', fontWeight: '700' }}>+{formatNumber(novel.readsDiff)}</span>}
            </div>
            <div className="novel-stat stat-comments" title="Reviews">
              <Icons.Comments /> {formatNumber(novel.reviews || novel.review_count)}
              {novel.reviewsDiff > 0 && <span style={{ fontSize: '0.65rem', color: '#ef4444', marginLeft: '2px', fontWeight: '700' }}>+{formatNumber(novel.reviewsDiff)}</span>}
            </div>
          </div>

          <div className="stats-divider" />

          <div className="stats-group secondary">
            <div className="novel-stat stat-rating" title="Rating">
              <Icons.Rating /> {formatRating(novel.rating)}
            </div>
            {novel.wordCount > 0 ? (
              <div className="novel-stat stat-words" title="Words">
                <Icons.Words /> {formatNumber(novel.wordCount)}
              </div>
            ) : (
              <div className="novel-stat stat-chapters" title="Chapters">
                <Icons.Chapters /> {novel.chapters || '0'}
              </div>
            )}
          </div>
        </div>

        {/* --- Multi-platform Rank Labels --- */}
        {novel.platformRanks && novel.platformCount > 1 && (
          <div className="platform-ranks-container">
            {novel.platformRanks.map((pr, i) => {
              const pInfo = PLATFORMS[pr.p] || { shortName: pr.p, color: '#999' };
              return (
                <div key={i} className="platform-rank-label" title={pInfo.name}>
                  <span className="p-dot" style={{ background: pInfo.color }} />
                  {pInfo.shortName}#{pr.r || '-'}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </Link>
  )
});

export default NovelCard;
