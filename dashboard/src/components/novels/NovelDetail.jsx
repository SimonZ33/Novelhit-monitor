'use client';

import React from 'react';
import BookGrid, { GridIcon, BookIcon } from './BookGrid'
import NovelHeader from './NovelHeader'
import NovelSynopsis from './NovelSynopsis'
import NovelTags from './NovelTags'
import Link from 'next/link'
import Image from 'next/image'
import { formatNumber, formatRating } from '@/utils/formatters'
import { t } from '@/utils/locales'
import { useLanguage } from '../../context/LanguageContext'

import { getGradientStyle } from '@/utils/design'

/**
 * 侧边栏推荐项组件 - 解决 map 循环中调用 useState 的问题
 */
function SidebarRecItem({ rec, formatNumber, formatRating }) {
  const [imgError, setImgError] = React.useState(false);
  const [imgLoaded, setImgLoaded] = React.useState(false);

  const coverUrl = rec.cover;
  const isCoverValid = coverUrl && !imgError;
  const { background } = getGradientStyle(rec.title);

  return (
    <div className="sidebar-rec-item">
      <a href={rec.url} target="_blank" rel="noopener noreferrer" className="rec-cover-mini" style={{ background }}>
        {!isCoverValid && (
          <div className="fallback-card-content mini">
            <span className="fallback-title-styled" style={{ fontSize: '0.6rem' }}>{rec.title}</span>
          </div>
        )}

        {coverUrl && (
          <Image
            src={coverUrl}
            alt={rec.title}
            className={`card-cover ${imgLoaded ? 'loaded' : 'loading'}`}
            width={80}
            height={112}
            onLoad={() => setImgLoaded(true)}
            onError={() => {
              setImgError(true);
              setImgLoaded(false);
            }}
            unoptimized={true}
          />
        )}
      </a>
      <div className="rec-details">
        <h4 className="rec-title-mini">{rec.title}</h4>
        <div className="rec-stats-mini">
          {rec.reviews ? (
            <span>💬 {formatNumber(rec.reviews)}</span>
          ) : (
            <span>👁️ {formatNumber(rec.reads)}</span>
          )}
          {rec.rating && <span>⭐ {formatRating(rec.rating)}</span>}
          {rec.chapters > 0 && <span>📑 {rec.chapters} Ch</span>}
          {rec.is_complete && <span className="rec-status-badge">Done</span>}
        </div>
        {rec.tags && rec.tags.length > 0 && (
          <div className="rec-tags-mini">
            {rec.tags.slice(0, 2).map((tag, i) => (
              <span key={i}>#{tag}</span>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

/**
 * 小说详情页主组件 - 已重构为更小的子组件
 */
export default function NovelDetail({ novel }) {
  const { language } = useLanguage();
  return (
    <div className="novel-detail">
      {/* 返回链接 */}
      <Link href="/" className="back-link" style={{ marginBottom: 'var(--spacing-lg)' }}>
        <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <line x1="19" y1="12" x2="5" y2="12"></line>
          <polyline points="12 19 5 12 12 5"></polyline>
        </svg>
        {t('nav.backToList', language)}
      </Link>

      <div className="detail-content-layout">
        {/* 左侧主内容区 */}
        <div className="detail-main-area">
          {/* 头部：封面、标题、作者、统计、操作按钮 */}
          <NovelHeader novel={novel} />

          {/* 简介区块 */}
          <NovelSynopsis novel={novel} />

          {/* 完整标签区块 */}
          <NovelTags tags={novel.originalTags} />

        </div>

        {/* 右侧侧边栏：同类小说推荐 (移回右侧) */}
        <aside className="detail-recommend-sidebar">
          <h3 className="sidebar-title">✨ {t('sections.recommendations', language)}</h3>
          <div className="sidebar-rec-list">
            {novel.related && novel.related.length > 0 ? (
              novel.related.map((rec, index) => (
                <SidebarRecItem
                  key={index}
                  rec={rec}
                  formatNumber={formatNumber}
                  formatRating={formatRating}
                />
              ))
            ) : (
              <p className="empty-mini">{t('sections.noRecommendations', language)}</p>
            )}
          </div>
        </aside>
      </div>

      <div className="detail-bottom-section">
        {/* 作者其他作品 */}
        <BookGrid
          title={t('sections.authorOthers', language)}
          icon={<BookIcon />}
          books={novel.authorBooks}
          emptyMessage={t('sections.noRecommendations', language)}
        />
      </div>
    </div>
  )
}
