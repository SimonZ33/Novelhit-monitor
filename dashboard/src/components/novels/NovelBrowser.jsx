'use client';

import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import PlatformTabs from '@/components/platforms/PlatformTabs';
import FilterPanel from '@/components/novels/FilterPanel';
import NovelGrid from '@/components/novels/NovelGrid';
import TagSidebar from '@/components/common/TagSidebar';
import { t } from '@/utils/locales';
import { PAGE_SIZE, PLATFORMS, PLATFORM_CATEGORIES } from '@/utils/constants';
import { useLanguage } from '../../context/LanguageContext';

/**
 * 主浏览器组件 - 双栏布局
 * 左侧: 平台 Tab + 官方分类 + 书籍网格 + 分页
 * 右侧: 21 个通用 Tag（跨平台查询）
 * 两种模式互斥：选 Tag 时跨全平台，选平台时只看当前平台
 */
export default function NovelBrowser({ initialBooks, initialPlatform = 'amazon' }) {
  const { language } = useLanguage();
  const [currentPlatform, setCurrentPlatform] = useState(initialPlatform);
  const [activeTag, setActiveTag] = useState(null);
  const [filters, setFilters] = useState(() => {
    const platformCats = PLATFORM_CATEGORIES[initialPlatform];
    const base = {
      sort: PLATFORMS[initialPlatform]?.defaultSort || 'reads',
      status: 'all',
      time: 'Daily',
    };

    if (platformCats && platformCats.genres) {
      const firstGenre = platformCats.genres[0];
      if (firstGenre === 'Top 10 in the US') {
        return { ...base, genre: firstGenre, type: null, category: firstGenre };
      } else {
        // types 可能是数组也可能是对象 (GoodNovel/Dreame)
        const typesList = Array.isArray(platformCats.types)
          ? platformCats.types
          : (platformCats.types[firstGenre] || []);
        const firstType = typesList[0]?.id || 'Popular';
        return { ...base, genre: firstGenre, type: firstType, category: `${firstGenre} ${firstType}` };
      }
    } else if (platformCats && Array.isArray(platformCats)) {
      return { ...base, category: platformCats[0]?.id || null };
    } else {
      return base;
    }
  });
  const [page, setPage] = useState(1);

  // Tag 模式 vs 平台模式
  const isTagMode = !!activeTag;

  const queryParams = isTagMode
    ? {
      tag: activeTag,
      dimension: '1',
      sort: filters.sort,
      status: filters.status,
      limit: PAGE_SIZE,
      offset: (page - 1) * PAGE_SIZE,
    }
    : {
      platform: currentPlatform,
      tag: filters.category,
      dimension: '0',
      sort: filters.sort,
      status: filters.status,
      limit: PAGE_SIZE,
      offset: (page - 1) * PAGE_SIZE,
    };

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
    // 强制实时：不再使用 initialData 和 staleTime
    staleTime: 0,
    gcTime: 0, // 确保切换筛选时重新抓取最新的
  });

  const books = data?.books || [];
  const total = data?.total || 0;
  const totalPages = Math.ceil(total / PAGE_SIZE);

  const handlePlatformChange = (platform) => {
    setCurrentPlatform(platform);
    setActiveTag(null);

    // 自动选中第一个分类
    const platformCats = PLATFORM_CATEGORIES[platform];
    let newFilters = {
      sort: PLATFORMS[platform]?.defaultSort || 'reads',
      status: 'all',
    };

    if (platformCats && platformCats.genres) {
      // 层次化平台 (Amazon, Wattpad, GoodNovel, Dreame)
      const firstGenre = platformCats.genres[0];
      if (firstGenre === 'Top 10 in the US') {
        newFilters.genre = firstGenre;
        newFilters.type = null;
        newFilters.category = firstGenre;
      } else {
        // types 可能是数组也可能是对象
        const typesList = Array.isArray(platformCats.types)
          ? platformCats.types
          : (platformCats.types[firstGenre] || []);
        const firstType = typesList[0]?.id || 'Popular';
        newFilters.genre = firstGenre;
        newFilters.type = firstType;

        // 根据平台决定连接符
        const isHierarchicalDash = ['goodnovel', 'dreame'].includes(platform);
        const separator = isHierarchicalDash ? '-' : ' ';
        newFilters.category = isHierarchicalDash
          ? `${firstGenre}${separator}${firstType}`
          : `${firstType}${separator}${firstGenre}`;
      }
      // 平铺平台 (Epub, Galatea, Joyread)
      newFilters.category = platformCats[0]?.id || null;
      if (platform === 'moboreader') {
        newFilters.time = 'Daily';
      }
    }

    setFilters(newFilters);
    setPage(1);
  };

  const handleTagSelect = (tag) => {
    setActiveTag(tag);
    setFilters((prev) => ({ ...prev, category: null }));
    setPage(1);
  };

  const handleFilterChange = (newFilters) => {
    setFilters((prev) => ({ ...prev, ...newFilters }));
    setPage(1);
  };

  const title = isTagMode
    ? `🏷️ ${t(`tags.${activeTag}`, language)}`
    : `${currentPlatform.charAt(0).toUpperCase() + currentPlatform.slice(1)} ${t('browser.trending', language)}`;

  const subtitle = isTagMode
    ? t('common.crossPlatform', language)
    : t(`categories.${filters.category}`, language) || t('browser.filterConditions', language);

  return (
    <div className="container">
      <PlatformTabs
        currentPlatform={isTagMode ? null : currentPlatform}
        onPlatformChange={handlePlatformChange}
      />

      <div className="browser-layout">
        {/* 左侧主区域 */}
        <div className="browser-main">
          <div className="page-header-compact">
            <h1>{title}</h1>
            <span className="novels-count">
              {total} {t('common.totalBooks', language)} · {t('common.page', language)} {page}/{totalPages || 1}
            </span>
          </div>

          {!isTagMode && (
            <FilterPanel
              currentPlatform={currentPlatform}
              filters={filters}
              onFilterChange={handleFilterChange}
            />
          )}

          {isTagMode && (
            <div className="filter-panel">
              <div className="filter-row">
                <div className="filter-group">
                  <label className="filter-label">{t('filters.sortBy', language)}</label>
                  <select
                    className="filter-select"
                    value={filters.sort}
                    onChange={(e) => handleFilterChange({ sort: e.target.value })}
                  >
                    {SORT_OPTIONS.map(opt => (
                      <option key={opt.value} value={opt.value}>
                        {t(opt.t, language)}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="filter-group">
                  <label className="filter-label">{t('filters.status', language)}</label>
                  <select
                    className="filter-select"
                    value={filters.status}
                    onChange={(e) => handleFilterChange({ status: e.target.value })}
                  >
                    <option value="all">{t('filters.statusAll', language)}</option>
                    <option value="completed">{t('filters.statusCompleted', language)}</option>
                    <option value="ongoing">{t('filters.statusOngoing', language)}</option>
                  </select>
                </div>
              </div>
            </div>
          )}

          <NovelGrid
            books={books}
            isLoading={isLoading}
            error={error}
          />

          {/* 分页 */}
          {totalPages > 1 && (
            <div className="pagination">
              <button
                className="pagination-btn"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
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
                      onClick={() => setPage(p)}
                    >
                      {p}
                    </button>
                  )
                )}
              </div>

              <button
                className="pagination-btn"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
              >
                {t('common.nextPage', language)}
              </button>
            </div>
          )}
        </div>

        {/* 右侧 Tag 侧栏 */}
        <TagSidebar activeTag={activeTag} onTagSelect={handleTagSelect} />
      </div>
    </div>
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
