'use client';

import { useCallback, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import ErrorBoundary from '@/components/common/ErrorBoundary';
import { useRouter, usePathname, useSearchParams } from 'next/navigation';
import Navbar from '@/components/layout/Navbar';
import FilterPanel from '@/components/novels/FilterPanel';
import NovelGrid from '@/components/novels/NovelGrid';
import TrendsBoard from '@/components/novels/TrendsBoard';
import TagSidebar from '@/components/common/TagSidebar';
import { t } from '@/utils/locales';
import Icons from '@/utils/icons';
import { PAGE_SIZE, PLATFORMS, SORT_OPTIONS } from '@/utils/constants';
import { useLanguage } from '../../context/LanguageContext';

/**
 * 主浏览器组件 - 双栏布局
 * 左侧: 平台 Tab + 官方分类 + 书籍网格 + 分页
 * 右侧: 21 个通用 Tag（跨平台查询）
 */
export default function NovelBrowser({ initialBooks, initialPlatform = 'amazon' }) {
  const { language } = useLanguage();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  // 从 URL 读取初始状态
  const activeTag = searchParams.get('tag');
  const viewMode = searchParams.get('view') || 'grid';
  const page = parseInt(searchParams.get('page') || '1');
  const isTagMode = !!activeTag;
  
  // Tag 模式下 p 缺失时默认为 null (全平台)，分类模式下默认为 initialPlatform
  const platform = searchParams.get('p') || (isTagMode ? null : initialPlatform);
  
  const filters = {
    genre: searchParams.get('genre'),
    type: searchParams.get('type'),
    category: searchParams.get('cat'),
    time: searchParams.get('time') || 'Daily',
    sort: searchParams.get('sort') || (viewMode === 'trends' ? 'trends_rise' : (PLATFORMS[platform]?.defaultSort || 'reads')),
    order: searchParams.get('order') || null,
    status: searchParams.get('status') || 'all',
    updatedWithin: searchParams.get('updatedWithin') || (viewMode === 'trends' ? '7d' : 'all'),
  };

  const queryParams = isTagMode
    ? {
      platform: platform && platform !== 'all' ? platform : null,
      tag: activeTag,
      dimension: '1',
      sort: filters.sort,
      order: filters.order, // 新增
      status: 'all', // 强制重置：跨平台模式不应用状态过滤
      updatedWithin: filters.updatedWithin,
      limit: PAGE_SIZE,
      offset: (page - 1) * PAGE_SIZE,
    }
    : {
      platform: platform,
      tag: filters.category,
      type: filters.type,
      time: filters.time,
      dimension: '0',
      sort: filters.sort,
      order: filters.order, // 新增
      status: filters.status,
      updatedWithin: filters.updatedWithin,
      limit: viewMode === 'trends' ? 20 : PAGE_SIZE,
      offset: viewMode === 'trends' ? 0 : (page - 1) * PAGE_SIZE,
    };

  const [initialQuerySignature] = useState(() => JSON.stringify(queryParams));
  const shouldUseInitialData = JSON.stringify(queryParams) === initialQuerySignature;

  const { data, isLoading, error } = useQuery({
    queryKey: ['books', queryParams],
    queryFn: async () => {
      const params = new URLSearchParams();
      Object.entries(queryParams).forEach(([k, v]) => {
        if (v != null) params.set(k, String(v));
      });
      const res = await fetch(`/api/books?${params}`);
      const json = await res.json();
      if (!json.success) throw new Error(json.error);
      return json.data;
    },
    initialData: shouldUseInitialData ? initialBooks : undefined,
    staleTime: 30000,
    gcTime: 300000,
  });

  const books = data?.books || [];
  const total = data?.total || 0;
  const totalPages = Math.ceil(total / PAGE_SIZE);

  // 统一的 URL 更新函数
  const updateParams = useCallback((newParams) => {
    const params = new URLSearchParams(searchParams.toString());
    
    Object.entries(newParams).forEach(([key, value]) => {
      if (value === null || value === undefined) {
        params.delete(key);
      } else {
        params.set(key, String(value));
      }
    });

    // 如果不是页码更新，则重置页码
    if (!newParams.page) {
      params.set('page', '1');
    }

    router.push(`${pathname}?${params.toString()}`, { scroll: false });
  }, [router, pathname, searchParams]);

  const handlePlatformChange = (newPlatform) => {
    const targetPlatform = newPlatform || 'global';

    // 切换平台时，重置绝大多数筛选
    updateParams({
      p: targetPlatform,
      genre: null,
      type: null,
      cat: null,
      tag: null,
      sort: PLATFORMS[targetPlatform]?.defaultSort || 'reads',
      order: null, // 重置排序方向
      status: 'all',
      view: null, // 重要：切换平台默认回到 Grid 视图，避免 Trends 模式参数残留
      updatedWithin: 'all',
    });
  };

  const handleTagSelect = (tag) => {
    // 跨平台 Tag 模式，应用默认设置：全平台、阅读量倒序、所有时间
    updateParams({
      tag: tag,
      p: null, // 全平台
      cat: null,
      genre: null,
      type: null,
      status: 'all',
      sort: 'reads', // 阅读量
      order: null,   // 默认倒序
      updatedWithin: 'all', // 所有时间
    });
  };

  const handleFilterChange = (newFilters) => {
    const mapped = {};
    if ('genre' in newFilters) mapped.genre = newFilters.genre;
    if ('type' in newFilters) mapped.type = newFilters.type;
    if ('category' in newFilters) mapped.cat = newFilters.category;
    if ('time' in newFilters) mapped.time = newFilters.time;
    if ('sort' in newFilters) mapped.sort = newFilters.sort;
    if ('order' in newFilters) mapped.order = newFilters.order; // 新增
    if ('status' in newFilters) mapped.status = newFilters.status;
    if ('updatedWithin' in newFilters) mapped.updatedWithin = newFilters.updatedWithin;
    
    updateParams(mapped);
  };

  const handleViewModeChange = (newView) => {
    const isTrends = newView === 'trends';
    updateParams({
      view: isTrends ? 'trends' : null,
      sort: isTrends ? 'trends_rise' : (PLATFORMS[platform]?.defaultSort || 'reads'),
      order: isTrends ? null : filters.order,
      updatedWithin: isTrends ? '7d' : 'all',
      // 保持分类筛选，除非是进入 Global 模式
      cat: filters.category,
      genre: filters.genre,
      type: filters.type,
      page: '1'
    });
  };

  const getSubtitle = () => {
    if (isTagMode) return t('common.crossPlatform', language);
    if (filters.category) {
      if (platform === 'moboreader' && filters.genre === 'Genres') {
        return filters.type || filters.category;
      }
      return filters.category;
    }
    return t('browser.filterConditions', language);
  };

  const title = isTagMode ? (
    <span style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
      <svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ opacity: 0.8 }}>
        <path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/><line x1="7" y1="7" x2="7.01" y2="7"/>
      </svg>
      {t(`tags.${activeTag}`, language)}
    </span>
  ) : platform === 'global' ? (
    <span style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
      <Icons.ranking size={28} style={{ color: 'var(--platform-color, #f59e0b)' }} />
      <span style={{ color: 'var(--platform-color, #f59e0b)', fontWeight: 'bold' }}>
        {t('platforms.global', language) || 'Global Momentum Ranking'}
      </span>
    </span>
  ) : (
    `${platform.charAt(0).toUpperCase() + platform.slice(1)} ${t('browser.trending', language)}`
  );

  const subtitle = getSubtitle();

  return (
    <>
      <Navbar
        currentPlatform={isTagMode ? null : platform}
        onPlatformChange={handlePlatformChange}
      />

      <div className="container">
        <ErrorBoundary>
          <div className="browser-layout">
            <div className="browser-main">
              <div className="page-header-compact">
                <h1>{title}</h1>
                <span className="novels-count">
                  {total} {t('common.totalBooks', language)} · {t('common.page', language)} {page}/{totalPages || 1}
                </span>
              </div>

              {!isTagMode && platform !== 'global' && (
                <FilterPanel
                  currentPlatform={platform}
                  filters={filters}
                  onFilterChange={handleFilterChange}
                  viewMode={viewMode}
                  onViewModeChange={handleViewModeChange}
                  onPlatformChange={handlePlatformChange}
                />
              )}

              {platform === 'global' && (
                <div className="filter-row" style={{ marginBottom: 'var(--spacing-lg)' }}>
                   <div className="novels-count" style={{ fontSize: '0.9rem', opacity: 0.7 }}>
                     {t('common.globalRankingDesc', language) || 'Cross-platform normalized momentum scores based on ranking, growth, and coverage.'}
                   </div>
                </div>
              )}

              {isTagMode && (
                  <div className="filter-row" style={{ gap: 'var(--spacing-lg)', marginBottom: 'var(--spacing-lg)', background: 'var(--bg-card)', padding: 'var(--spacing-md)', borderRadius: 'var(--radius-md)', border: '1px solid var(--border-glass)' }}>
                    <div className="filter-group-mini">
                      <label className="filter-label-mini">{t('filters.platform', language) || 'Platform'}</label>
                      <select
                        className="filter-select-pro"
                        value={platform || 'all'}
                        onChange={(e) => updateParams({ p: e.target.value === 'all' ? null : e.target.value })}
                        style={{ minWidth: '140px' }}
                      >
                        <option value="all">All Platforms</option>
                        {Object.values(PLATFORMS).filter(p => !p.isVirtual).map(p => (
                          <option key={p.id} value={p.id}>{p.name}</option>
                        ))}
                      </select>
                    </div>
                    
                    <div className="filter-group-mini">
                      <label className="filter-label-mini">{t('filters.sortBy', language)}</label>
                      <select
                        className="filter-select-pro"
                        value={filters.sort}
                        onChange={(e) => handleFilterChange({ sort: e.target.value })}
                        style={{ minWidth: '160px' }}
                      >
                        {SORT_OPTIONS.map(opt => (
                          <option key={opt.value} value={opt.value}>
                            {t(opt.t, language)}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div className="filter-group-mini">
                      <label className="filter-label-mini">{t('stats.updatedAt', language)}</label>
                      <select
                        className="filter-select-pro"
                        value={filters.updatedWithin}
                        onChange={(e) => handleFilterChange({ updatedWithin: e.target.value })}
                        style={{ minWidth: '160px' }}
                      >
                        <option value="all">{t('filters.timeAll', language)}</option>
                        <option value="24h">{t('filters.time24h', language)}</option>
                        <option value="48h">{t('filters.time48h', language)}</option>
                        <option value="3d">{t('filters.time3d', language)}</option>
                        <option value="7d">{t('filters.time7d', language)}</option>
                      </select>
                    </div>
                  </div>
              )}

              {viewMode === 'trends' && !isTagMode ? (
                <TrendsBoard books={books} platform={platform} isLoading={isLoading} trendType={filters.sort === 'trends_fall' ? 'fall' : 'rise'} />
              ) : (
                <NovelGrid
                  books={books}
                  isLoading={isLoading}
                  error={error}
                />
              )}

              {totalPages > 1 && viewMode !== 'trends' && (
                <div className="pagination">
                  <button
                    className="pagination-btn"
                    disabled={page <= 1}
                    onClick={() => updateParams({ page: page - 1 })}
                  >
                    {t('common.prevPage', language)}
                  </button>

                  <div className="pagination-pages">
                    {generatePageNumbers(page, totalPages).map((p, i) =>
                      p === '...' ? (
                        <span key={`dots-${i}`} className="pagination-dots">…</span>
                      ) : (
                        <button
                          key={p}
                          className={`pagination-num ${page === p ? 'active' : ''}`}
                          onClick={() => updateParams({ page: p })}
                        >
                          {p}
                        </button>
                      )
                    )}
                  </div>

                  <button
                    className="pagination-btn"
                    disabled={page >= totalPages}
                    onClick={() => updateParams({ page: page + 1 })}
                  >
                    {t('common.nextPage', language)}
                  </button>
                </div>
              )}
            </div>

            <TagSidebar activeTag={activeTag} onTagSelect={handleTagSelect} />
          </div>
        </ErrorBoundary>
      </div>
    </>
  );
}

function generatePageNumbers(current, total) {
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1);
  const pages = [];
  pages.push(1);
  if (current > 3) pages.push('...');
  const start = Math.max(2, current - 1);
  const end = Math.min(total - 1, current + 1);
  for (let i = start; i <= end; i++) pages.push(i);
  if (current < total - 2) pages.push('...');
  pages.push(total);
  return pages;
}
