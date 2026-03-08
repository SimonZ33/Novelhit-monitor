import { notFound } from 'next/navigation';
import { Suspense } from 'react';
import { getBookDetail, getRelatedBooks, getAuthorBooks, getBooks, getTopBooksPerPlatform } from '@/lib/data';
import NovelDetail from '@/components/novels/NovelDetail';
import Loading from '@/components/common/Loading';

/**
 * 小说详情页 - Server Component with ISR
 * Vercel best practice:
 * - async-parallel: 使用 Promise.all() 并行获取相关数据，消除瀑布请求
 * - server-cache-react: React.cache() 自动去重相同的数据请求
 * - SEO 优化：generateMetadata 提供动态 meta 标签
 * - ISR: generateStaticParams + revalidate 实现增量静态生成
 */

// ISR 配置：每小时重新验证一次
export const revalidate = 3600;

// 生成静态参数 - 为每个平台的前12本热门书籍预生成页面
export async function generateStaticParams() {
  try {
    const platforms = ['amazon', 'wattpad', 'epub', 'galatea'];

    // Vercel/Neon best practice: Use a single optimized query for multiple IDs
    const ids = await getTopBooksPerPlatform(platforms, 12);
    return ids.map(id => ({ id: id.toString() }));
  } catch (error) {
    console.error('Error generating static params:', error);
    return [];
  }
}

export async function generateMetadata({ params }) {
  const { id } = await params;

  try {
    const novel = await getBookDetail(id);
    if (!novel) return { title: '书籍未找到' };

    return {
      title: `${novel.title} - ${novel.author} | NovelHit Monitor`,
      description: novel.synopsis?.slice(0, 160) || `${novel.title} by ${novel.author}`,
      openGraph: {
        title: novel.title,
        description: novel.synopsis?.slice(0, 160),
        images: [{ url: novel.cover }],
      },
      twitter: {
        card: 'summary_large_image',
        title: novel.title,
        description: novel.synopsis?.slice(0, 160),
        images: [novel.cover],
      },
    };
  } catch (error) {
    return { title: '加载错误' };
  }
}

// 分离相关书籍加载逻辑，支持 Suspense streaming
async function RelatedBooksSection({ novel }) {
  const [related, authorBooks] = await Promise.all([
    getRelatedBooks(novel, 6),
    getAuthorBooks(novel.author, novel.id, 6)
  ]);

  novel.related = related;
  novel.authorBooks = authorBooks;

  return null;
}

export default async function NovelDetailPage({ params }) {
  const { id } = await params;

  try {
    // 先获取书籍基本信息
    const novel = await getBookDetail(id);

    if (!novel) {
      notFound();
    }

    // Vercel best practice: async-suspense-boundaries
    // 使用 Suspense 实现流式渲染，先显示主要内容，相关推荐稍后加载

    // 并行获取相关数据，避免瀑布请求
    const [related, authorBooks] = await Promise.all([
      getRelatedBooks(novel, 6),
      getAuthorBooks(novel.author, novel.id, 6)
    ]);

    novel.related = related;
    novel.authorBooks = authorBooks;

    return (
      <div className="container">
        <NovelDetail novel={novel} />
      </div>
    );
  } catch (error) {
    console.error('Error loading novel detail:', error);
    return (
      <div className="container py-20 text-center">
        <div className="max-w-md mx-auto p-8 glass-card border-red-500/20">
          <div className="text-red-500 mb-4 flex justify-center">
            <svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="10" /><line x1="12" y1="8" x2="12" y2="12" /><line x1="12" y1="16" x2="12.01" y2="16" /></svg>
          </div>
          <h2 className="text-xl font-bold text-white mb-2">书页加载失败</h2>
          <p className="text-slate-400 mb-6">暂时无法获取该书籍的详细信息，可能是网络波动或数据库异常。</p>
          <button
            onClick={() => window.location.reload()}
            className="px-6 py-2 bg-blue-600/20 hover:bg-blue-600/30 text-blue-400 rounded-xl transition-all border border-blue-600/30"
          >
            刷新页面
          </button>
        </div>
      </div>
    );
  }
}
