import { SORT_OPTIONS, STATUS_OPTIONS, PLATFORM_CATEGORIES, PLATFORMS } from '@/utils/constants';
import { t } from '@/utils/locales';
import { useLanguage } from '../../context/LanguageContext';

/**
 * 筛选面板 - 平台官方分类 + 排序 + 状态
 * 通用 Tag 已移至右侧栏 TagSidebar
 */
export default function FilterPanel({ currentPlatform, filters, onFilterChange }) {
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
    <div className="filter-panel">
      <div className="filter-row">
        <div className="filter-group">
          <label className="filter-label">{t('filters.sortBy', language)}</label>
          <select
            className="filter-select"
            value={filters.sort}
            onChange={(e) => onFilterChange({ sort: e.target.value })}
          >
            {sortedOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {t(option.t, language)}
              </option>
            ))}
          </select>
        </div>

        {currentPlatform !== 'amazon' && (
          <div className="filter-group">
            <label className="filter-label">{t('filters.status', language)}</label>
            <select
              className="filter-select"
              value={filters.status}
              onChange={(e) => onFilterChange({ status: e.target.value })}
            >
              {STATUS_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {t(option.t, language)}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {/* 平台官方分类标签 - 层级结构 */}
      {categories && (
        <div className="filter-row" style={{ marginTop: '12px' }}>
          <div className="filter-group" style={{ flex: 1 }}>
            <label className="filter-label">
              📂 {currentPlatform.charAt(0).toUpperCase() + currentPlatform.slice(1)} {t('filters.platformCategory', language)}
            </label>

            {/* 第一层：Genre (如果是对象则为层级结构) */}
            {categories.genres ? (
              <>
                <div className="filter-tags" style={{ marginBottom: '8px' }}>
                  {categories.genres.map((genre) => (
                    <span
                      key={genre}
                      className={`filter-tag ${filters.genre === genre ? 'active' : ''}`}
                      onClick={() => {
                        const newGenre = filters.genre === genre ? null : genre;
                        // 切换 Genre 时，重置 Type 为 null，设置 category 为新 Genre
                        onFilterChange({
                          genre: newGenre,
                          type: null,
                          category: newGenre
                        });
                      }}
                    >
                      {t(`categories.${genre}`, language) || genre}
                      {genre === 'Top 10 in the US' && filters.genre === genre && (
                        <a
                          href="https://www.wattpad.com/home"
                          target="_blank"
                          rel="noopener noreferrer"
                          className="external-link-inline"
                          onClick={(e) => e.stopPropagation()}
                          title="View on Wattpad"
                        >
                          ↗️
                        </a>
                      )}
                    </span>
                  ))}
                </div>

                {/* 第二层：具体题材 Sub-Tags */}
                {filters.genre && !['Top 10 in the US'].includes(filters.genre) && (
                  <>
                    <div className="filter-tags sub-tags" style={{ paddingLeft: '20px', borderLeft: '2px solid #ddd', marginLeft: '10px' }}>
                      {(Array.isArray(categories.types) ? categories.types : (categories.types[filters.genre] || [])).map((type) => (
                        <span
                          key={type.id}
                          className={`filter-tag mini ${filters.type === type.id ? 'active' : ''}`}
                          onClick={() => {
                            let categoryStr = '';
                            if (currentPlatform === 'moboreader') {
                              categoryStr = filters.genre === 'Rankings'
                                ? `${type.id}-${filters.time || 'Daily'}`
                                : type.id;
                            } else {
                              const isHierarchicalDash = ['goodnovel', 'dreame'].includes(currentPlatform);
                              const separator = isHierarchicalDash ? '-' : ' ';
                              categoryStr = isHierarchicalDash
                                ? `${filters.genre}${separator}${type.id}`
                                : `${type.id}${separator}${filters.genre}`;
                            }

                            onFilterChange({
                              type: type.id,
                              category: categoryStr
                            });
                          }}
                        >
                          {t(`categories.${type.name}`, language) || type.name}
                        </span>
                      ))}
                    </div>

                    {/* 第三层：时间维度 (Moboreader Rankings) */}
                    {currentPlatform === 'moboreader' && filters.genre === 'Rankings' && categories.types.time_filters && (
                      <div className="filter-tags time-tags" style={{ paddingLeft: '40px', marginTop: '4px' }}>
                        {categories.types.time_filters.map((time) => (
                          <span
                            key={time}
                            className={`filter-tag micro ${filters.time === time ? 'active' : ''}`}
                            onClick={() => {
                              onFilterChange({
                                time: time,
                                category: `${filters.type || 'Most Sold'}-${time}`
                              });
                            }}
                          >
                            {t(`filters.${time.toLowerCase()}`, language) || time}
                          </span>
                        ))}
                      </div>
                    )}
                  </>
                )}
              </>
            ) : (
              /* 普通平铺结构 (Epub/Galatea) */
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
        </div>
      )}
    </div>
  );
}
