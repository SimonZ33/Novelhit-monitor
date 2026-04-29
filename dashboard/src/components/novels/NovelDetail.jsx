'use client';

import React from 'react';
import BookGrid, { GridIcon, BookIcon } from './BookGrid'
import NovelHeader from './NovelHeader'
import NovelSynopsis from './NovelSynopsis'
import NovelTags from './NovelTags'
import Link from 'next/link'
import Image from 'next/image'
import { useRouter } from 'next/navigation'
import { formatNumber, formatRating } from '@/utils/formatters'
import { t } from '@/utils/locales'
import { useLanguage } from '../../context/LanguageContext'

import { getGradientStyle } from '@/utils/design'

const SidebarIcons = {
  Reads: () => (
    <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" style={{ opacity: 0.8 }}>
      <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/>
    </svg>
  ),
  Comments: () => (
    <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" style={{ opacity: 0.8 }}>
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
    </svg>
  ),
  Rating: () => (
    <svg viewBox="0 0 24 24" width="12" height="12" fill="currentColor" stroke="none" style={{ color: '#ffb400' }}>
      <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>
    </svg>
  ),
  Chapters: () => (
    <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" style={{ opacity: 0.8 }}>
      <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>
    </svg>
  )
};

/**
 * 侧边栏推荐项组件 - 解决 map 循环中调用 useState 的问题
 */
function SidebarRecItem({ rec, formatNumber, formatRating }) {
  const [imgError, setImgError] = React.useState(false);
  const { background } = getGradientStyle(rec.title);

  return (
    <Link 
      href={`/novels/${rec.id}`} 
      className="rec-card" 
      style={{ marginBottom: 'var(--spacing-md)', display: 'flex', gap: 'var(--spacing-md)' }}
    >
      <div className="rec-cover-mini" style={{ background, marginBottom: '0', display: 'flex', flexShrink: 0 }}>
        {!rec.cover || imgError ? (
          <div className="fallback-card-content mini">
            <span className="fallback-title-styled" style={{ fontSize: '0.6rem' }}>{rec.title}</span>
          </div>
        ) : (
          <Image
            src={rec.cover}
            alt={rec.title}
            className="rec-cover"
            width={70}
            height={100}
            style={{ width: '70px', height: '100px' }}
            onError={() => setImgError(true)}
            unoptimized={true}
          />
        )}
      </div>

      <div className="rec-info" style={{ display: 'flex', flexDirection: 'column', gap: '2px', flex: 1, minWidth: 0, padding: '2px 0' }}>
        <h4 className="novel-title" style={{ fontSize: '0.8rem', fontWeight: '600', marginBottom: '6px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
          {rec.title}
        </h4>
        
        <div className="novel-stats-grid">
          <div className="stats-group primary">
            <div className="novel-stat stat-reads" title="Reads">
              <SidebarIcons.Reads />
              {formatNumber(rec.reads)}
            </div>
          </div>

          <div className="stats-divider" />

          <div className="stats-group secondary">
            <div className="novel-stat stat-rating" title="Rating">
              <SidebarIcons.Rating />
              {formatRating(rec.rating)}
            </div>
            <div className="novel-stat stat-chapters" title="Chapters">
              <SidebarIcons.Chapters />
              {rec.chapters || '0'}
            </div>
          </div>
        </div>
      </div>
    </Link>
  );
}

/**
 * 小说详情页主组件 - 已重构为更小的子组件
 */
export default function NovelDetail({ novel }) {
  const { language } = useLanguage();
  const router = useRouter();

  const handleBack = (e) => {
    e.preventDefault();
    if (window.history.length > 1) {
      router.back();
    } else {
      router.push('/');
    }
  };

  return (
    <div className="novel-detail">
      {/* 返回链接 */}
      <Link
        href="/"
        onClick={handleBack} 
        className="back-link" 
        style={{ marginBottom: 'var(--spacing-lg)', cursor: 'pointer' }}
      >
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
          <h3 className="sidebar-title">
            <svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor" style={{ color: '#fbbf24', opacity: 0.9 }}>
              <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>
            </svg>
            {t('sections.recommendations', language)}
          </h3>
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
