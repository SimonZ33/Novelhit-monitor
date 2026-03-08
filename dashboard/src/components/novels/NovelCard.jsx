'use client';

import React from 'react';
import Link from 'next/link'
import Image from 'next/image'
import { formatNumber, formatRating } from '@/utils/formatters'
import { t } from '@/utils/locales'
import { useLanguage } from '../../context/LanguageContext'
import { getGradientStyle } from '@/utils/design'
import { PLATFORMS } from '@/utils/constants'

/**
 * 判断封面 URL 是否有效（排除 placeholder 和空值）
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
 * 从 URL 提取 Wattpad 故事 ID (例如 /story/123456)
 */
const getDisplayId = (novel) => {
  if (novel.platform === 'wattpad') {
    return novel.rank_order; // 用户要求显示 <div class="bb0Gk">1</div> 里的数字，即排名
  }
  return novel.id;
};

/**
 * 小说卡片组件 - UI/UX Pro Max 增强版
 * 使用 React.memo 避免在父组件状态变化时进行不必要的重绘
 */
const NovelCard = React.memo(function NovelCard({ novel, index = 0 }) {
  const { language } = useLanguage();
  const [imgError, setImgError] = React.useState(false);
  const [imgLoaded, setImgLoaded] = React.useState(false);

  const coverUrl = novel.cover;
  const isCoverValid = isValidCover(coverUrl) && !imgError;
  const { background } = getGradientStyle(novel.title);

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
              // 避免在已知无效或已报错的情况下重复触发错误日志
              if (isValidCover(coverUrl)) {
                console.error(`Failed to load cover: ${coverUrl}`);
              }
              setImgError(true);
              setImgLoaded(false);
            }}
            unoptimized={true}
          />
        )}

        <div className="platform-badge" style={{ backgroundColor: 'rgba(0,0,0,0.6)' }}>
          {t(`platforms.${novel.platform}`, language) || novel.platform}
        </div>

        {/* 顶部左侧徽章 (仅在特定榜单显示) */}
        {(
          (novel.platform === 'wattpad' && (String(novel.category).includes('Hot') || String(novel.category).includes('Top 10'))) ||
          (novel.platform === 'goodnovel' && String(novel.category).includes('Ranking')) ||
          (['epub', 'galatea', 'dreame', 'joyread', 'moboreader'].includes(novel.platform) && novel.rank_order > 0 && novel.rank_order <= 100)
        ) && (
            <div className={`rank-badge ${novel.rank_order > 0 && novel.rank_order <= 3 ? 'top-3' : ''}`}>
              {novel.rank_order || '0'}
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
        <p className="novel-author">
          <span>👤</span> {novel.author}
        </p>

        <div className="novel-stats">
          {!PLATFORMS[novel.platform]?.hiddenMetrics?.includes('reads') && (
            <div className={`novel-stat ${PLATFORMS[novel.platform]?.primaryMetric === 'reads' ? 'highlight' : ''}`}>
              <span>👁️</span> {formatNumber(novel.reads)}
            </div>
          )}
          {!PLATFORMS[novel.platform]?.hiddenMetrics?.includes('reviews') && (
            <div className={`novel-stat ${PLATFORMS[novel.platform]?.primaryMetric === 'reviews' ? 'highlight' : ''}`}>
              <span>💬</span> {formatNumber(novel.reviews || novel.review_count)}
            </div>
          )}
          {!PLATFORMS[novel.platform]?.hiddenMetrics?.includes('rating') && novel.rating > 0 && (
            <div className="novel-stat">
              <span>⭐</span> {formatRating(novel.rating)}
            </div>
          )}
          {!PLATFORMS[novel.platform]?.hiddenMetrics?.includes('chapters') && novel.chapters > 0 && (
            <div className="novel-stat">
              <span>📖</span> {novel.chapters}
            </div>
          )}
        </div>
      </div>
    </Link>
  )
});

export default NovelCard;
