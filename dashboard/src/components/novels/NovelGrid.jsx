import { memo } from 'react';
import NovelCard from './NovelCard'
import NovelGridSkeleton from './NovelSkeleton'
import { t } from '@/utils/locales'
import { useLanguage } from '../../context/LanguageContext'

/**
 * 书籍网格组件 - 性能优化版
 * 使用 React.memo 减少非必要重绘
 */
const NovelGrid = memo(function NovelGrid({ books, isLoading, error }) {
  const { language } = useLanguage();

  if (isLoading) {
    return <NovelGridSkeleton count={30} />
  }

  if (error) {
    return (
      <div className="flex flex-col items-center justify-center p-20 glass-card border-red-500/20">
        <div className="text-red-500 mb-4 italic font-mono">Error: {error.message}</div>
        <button
          onClick={() => window.location.reload()}
          className="px-6 py-2 bg-white/5 hover:bg-white/10 text-white rounded-xl transition-all"
        >
          {t('common.retry', language) || 'Retry'}
        </button>
      </div>
    )
  }

  if (!books || books.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center p-40 glass-card">
        <div className="text-slate-500 text-lg">{t('sections.noData', language)}</div>
      </div>
    )
  }

  return (
    <div className="novels-grid">
      {books.map((book, index) => (
        <NovelCard key={book.id} novel={book} index={index} />
      ))}
    </div>
  )
});

export default NovelGrid;
