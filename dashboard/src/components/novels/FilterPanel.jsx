import { SORT_OPTIONS, STATUS_OPTIONS, TIME_OPTIONS, PLATFORM_CATEGORIES, PLATFORMS } from '@/utils/constants';
import { t } from '@/utils/locales';
import { useLanguage } from '../../context/LanguageContext';

/**
 * 筛选面板 - 平台官方分类 + 排序 + 状态 + 时间
 * 通用 Tag 已移至右侧栏 TagSidebar
 */
export default function FilterPanel({
  currentPlatform,
  filters,
  onFilterChange,
  viewMode = 'grid',
  onViewModeChange,
  onPlatformChange
}) {
  const { language } = useLanguage();
  const categories = PLATFORM_CATEGORIES[currentPlatform] || [];

  // 根据当前平台动态调整排序选项顺序并过滤
  const allowedSorts = PLATFORMS[currentPlatform]?.allowedSorts;
  const sortedOptions = SORT_OPTIONS
    .filter(opt => !allowedSorts || allowedSorts.includes(opt.value))
    .sort((a, b) => {
      const defaultSort = PLATFORMS[currentPlatform]?.defaultSort;
      if (a.value === defaultSort) return -1;
      if (b.value === defaultSort) return 1;
      return 0;
    });

  return (
    <div className="filter-panel-v2">
      <button
        onClick={() => onFilterChange({ category: null, genre: null, type: null, status: 'all', updatedWithin: 'all', sort: PLATFORMS[currentPlatform]?.defaultSort || 'reads', order: null })}
        className="reset-button-pro"
        title="Reset all filters"
      >
        <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" /><path d="M3 3v5h5" /></svg>
        {t('filters.reset', language) || 'Reset'}
      </button>

      <div className="filter-layout-wrapper">
        {/* Left Side: Control Center */}
        <div className="filter-sidebar-control">
          <div className="filter-label-pro">
            {t('filters.controlCenter', language) || 'Control Center'}
          </div>
          
          <div className="filter-control-group">
            {/* View Mode Switcher */}
            <div className="view-mode-switcher" style={{ gridColumn: 'span 2' }}>
                <button 
                  className={`view-mode-btn ${viewMode === 'grid' ? 'active grid' : ''}`}
                  onClick={() => onViewModeChange && onViewModeChange('grid')}
                >
                  <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="inline mr-1"><rect x="3" y="3" width="7" height="7"></rect><rect x="14" y="3" width="7" height="7"></rect><rect x="14" y="14" width="7" height="7"></rect><rect x="3" y="14" width="7" height="7"></rect></svg>
                  {t('filters.viewNormal', language)}
                </button>
                <button 
                  className={`view-mode-btn ${viewMode === 'trends' ? 'active trends' : ''}`}
                  onClick={() => onViewModeChange && onViewModeChange('trends')}
                >
                  <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="inline mr-1"><polyline points="23 6 13.5 15.5 8.5 10.5 1 18"></polyline><polyline points="17 6 23 6 23 12"></polyline></svg>
                  {t('filters.viewTrends', language)}
                </button>
            </div>
            
            <div className="filter-group-mini" style={{ gridColumn: 'span 2' }}>
              <label className="filter-label-mini">{t('filters.platform', language) || 'Platform'}</label>
              <select
                className="filter-select-pro"
                value={currentPlatform || 'all'}
                onChange={(e) => onPlatformChange && onPlatformChange(e.target.value === 'all' ? null : e.target.value)}
              >
                <option value="all">All Platforms</option>
                {Object.values(PLATFORMS).filter(p => !p.isVirtual).map(p => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </select>
            </div>

            <div className="filter-group-mini" style={{ gridColumn: 'span 2' }}>
              <label className="filter-label-mini">
                {viewMode === 'trends' ? 'Board Type' : t('filters.sortBy', language)}
              </label>
              <div className="sort-control-wrapper">
                <select
                  className="filter-select-pro"
                  value={viewMode === 'trends' ? (filters.sort === 'trends_fall' ? 'trends_fall' : 'trends_rise') : filters.sort}
                  onChange={(e) => onFilterChange({ sort: e.target.value })}
                >
                  {viewMode === 'trends' ? (
                    <>
                      <option value="trends_rise">Rising Stars (Top 20)</option>
                      <option value="trends_fall">Cooling Down (Top 20)</option>
                    </>
                  ) : (
                    sortedOptions.filter(opt => !opt.value.startsWith('trends_')).map((option) => (
                      <option key={option.value} value={option.value}>
                        {t(option.t, language)}
                      </option>
                    ))
                  )}
                </select>
                
                {viewMode !== 'trends' && (
                  <button 
                    className={`sort-order-btn ${filters.order ? 'active' : ''}`}
                    onClick={() => onFilterChange({ order: filters.order === 'asc' ? 'desc' : 'asc' })}
                    title={filters.order === 'asc' ? 'Switch to Descending' : 'Switch to Ascending'}
                  >
                    {filters.order === 'asc' ? (
                      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><path d="M7 11l5-5 5 5M7 17l5-5 5 5"/></svg>
                    ) : (
                      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><path d="M7 13l5 5 5-5M7 7l5 5 5-5"/></svg>
                    )}
                  </button>
                )}
              </div>
            </div>

            {PLATFORMS[currentPlatform]?.hasStatus && viewMode === 'grid' && (
              <div className="filter-group-mini">
                <label className="filter-label-mini">{t('filters.status', language)}</label>
                <select
                  className="filter-select-pro"
                  value={filters.status}
                  onChange={(e) => onFilterChange({ status: e.target.value })}
                >
                  {STATUS_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value} style={{ backgroundColor: 'var(--bg-card)', color: 'var(--text-primary)' }}>
                      {t(option.t, language)}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className={`filter-group-mini ${!(PLATFORMS[currentPlatform]?.hasStatus && viewMode === 'grid') ? 'span-2' : ''}`} style={!(PLATFORMS[currentPlatform]?.hasStatus && viewMode === 'grid') ? { gridColumn: 'span 2' } : {}}>
              <label className="filter-label-mini">{t('stats.updatedAt', language)}</label>
              <select
                className="filter-select-pro"
                value={filters.updatedWithin || 'all'}
                onChange={(e) => onFilterChange({ updatedWithin: e.target.value })}
              >
                {TIME_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {t(option.t, language)}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>

        {/* Right Side: Categories & Subsets */}
        <div className={`filter-main-categories ${viewMode === 'trends' ? 'locked' : ''}`}>
          {viewMode === 'trends' && (
            <div className="locked-indicator">
              <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path></svg>
              Locked in Trends
            </div>
          )}
          {/* Tile 2: Platform Categories */}
          {categories && (
            <div className="filter-category-section">
              <div className="filter-label-pro">
                {PLATFORMS[currentPlatform]?.name || currentPlatform} {t('filters.categories', language) || 'Categories'}
              </div>

              {/* 第一层：Genre */}
              {categories.genres ? (
                <div className="filter-tags" style={{ gap: '8px' }}>
                  {categories.genres.map((genre) => (
                    <span
                      key={genre}
                      className={`filter-tag ${filters.genre === genre ? 'active' : ''}`}
                      onClick={() => {
                        const newGenre = filters.genre === genre ? null : genre;
                        let newType = null;
                        let newCategory = newGenre;
                        let newTime = filters.time || 'Daily';

                        if (newGenre === 'Rankings' || newGenre === 'Ranking') {
                          const typesList = Array.isArray(categories.types)
                            ? categories.types
                            : (categories.types[newGenre] || categories.types['Rankings'] || categories.types['Ranking'] || []);
                          if (typesList.length > 0) {
                            newType = typesList[0].id;
                            if (currentPlatform === 'moboreader') {
                              newCategory = `Rankings-${newType}-${newTime}`;
                            } else if (['epub', 'galatea', 'joyread'].includes(currentPlatform)) {
                              newCategory = newType;
                            } else {
                              const isHierarchicalDash = ['goodnovel', 'dreame'].includes(currentPlatform);
                              const separator = isHierarchicalDash ? '-' : ' ';
                              newCategory = `${newGenre}${separator}${newType}`;
                            }
                          }
                        }

                        onFilterChange({
                          genre: newGenre,
                          type: newType,
                          category: newCategory,
                          time: newGenre === 'Rankings' ? (filters.time || 'Daily') : (newGenre ? newTime : null)
                        });
                      }}
                    >
                      {t(`categories.${genre}`, language) || genre}
                      {genre === 'Top 10 in the US' && currentPlatform === 'wattpad' && (
                        <span 
                          onClick={(e) => { e.stopPropagation(); window.open('https://www.wattpad.com/home', '_blank'); }}
                          style={{ marginLeft: '6px', opacity: 0.6, cursor: 'pointer', display: 'inline-flex', alignItems: 'center' }}
                          title="Open Wattpad Home"
                        >
                          <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path><polyline points="15 3 21 3 21 9"></polyline><line x1="10" y1="14" x2="21" y2="3"></line></svg>
                        </span>
                      )}
                    </span>
                  ))}
                </div>
              ) : (
                <div className="filter-tags">
                  {categories.map((cat) => (
                    <span
                      key={cat.id}
                      className={`filter-tag ${filters.category === cat.id ? 'active' : ''}`}
                      onClick={() => onFilterChange({ category: filters.category === cat.id ? null : cat.id })}
                    >
                      {t(`categories.${cat.name}`, language) || cat.name}
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Tile 3: Sub-Categories */}
          {filters.genre && !['Top 10 in the US'].includes(filters.genre) && (
            <div className="filter-subset-section" style={{ marginTop: '16px', paddingTop: '16px', borderTop: '1px solid var(--border-glass)' }}>
              <div className="filter-label-pro" style={{ color: 'var(--primary)' }}>
                {t(`categories.${filters.genre}`, language) || filters.genre} {t('filters.subsets', language) || 'Refinements'}
              </div>
              
              <div className="filter-tags sub-tags">
                {(Array.isArray(categories.types) ? categories.types : (categories.types[filters.genre] || [])).map((type) => (
                  <span
                    key={type.id}
                    className={`filter-tag mini ${filters.type === type.id ? 'active' : ''}`}
                    onClick={() => {
                      const isDeselect = filters.type === type.id;
                      const newType = isDeselect ? null : type.id;
                      
                      let categoryStr = '';
                      if (isDeselect) {
                        categoryStr = filters.genre;
                      } else if (currentPlatform === 'moboreader') {
                        if (filters.genre === 'Rankings') {
                          // Rankings-Most Read-Daily 形式
                          categoryStr = `Rankings-${type.id}-${filters.time || 'Daily'}`;
                        } else {
                          // Genres-Romance 形式（与 DB category 格式对齐）
                          categoryStr = `Genres-${type.id}`;
                        }
                      } else if (['epub', 'galatea', 'joyread'].includes(currentPlatform)) {
                        // 🛡️ 修复：Epub, Galatea, Joyread 现在也遵循 Genres-/Rankings- 前缀标准
                        const isRanking = type.id.startsWith('Hottest') || type.id.includes('Rank');
                        const prefix = isRanking ? 'Rankings-' : 'Genres-';
                        categoryStr = `${prefix}${type.id}`;
                      } else {
                        const isHierarchicalDash = ['goodnovel', 'dreame'].includes(currentPlatform);
                        const separator = isHierarchicalDash ? '-' : ' ';
                        categoryStr = isHierarchicalDash
                          ? `${filters.genre}${separator}${type.id}`
                          : `${type.id}${separator}${filters.genre}`;
                      }

                      onFilterChange({
                        type: newType,
                        category: categoryStr
                      });
                    }}
                  >
                    {t(`categories.${type.name}`, language) || type.name}
                  </span>
                ))}
              </div>

              {/* Time filters for Moboreader */}
              {currentPlatform === 'moboreader' && filters.genre === 'Rankings' && categories.types.time_filters && (
                <div className="filter-tags time-tags" style={{ marginTop: '12px', borderTop: '1px solid rgba(255,255,255,0.05)', paddingTop: '12px' }}>
                  {categories.types.time_filters.map((time) => (
                    <span
                      key={time}
                      className={`filter-tag micro ${filters.time === time ? 'active' : ''}`}
                      onClick={() => {
                        const isDeselect = filters.time === time;
                        const newTime = isDeselect ? 'Daily' : time;
                        onFilterChange({
                          time: newTime,
                          category: `Rankings-${filters.type || 'Most Sold'}-${newTime}`
                        });
                      }}
                    >
                      {t(`filters.${time.toLowerCase()}`, language) || time}
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
