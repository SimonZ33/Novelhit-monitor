import { notFound } from 'next/navigation';
import { Suspense } from 'react';
import { getBookDetail, getRelatedBooks, getAuthorBooks, getBooks, getTopBooksPerPlatform } from '@/lib/data';
import NovelDetail from '@/components/novels/NovelDetail';
import Navbar from '@/components/layout/Navbar';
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

  // 获取书籍基本信息
  const novel = await getBookDetail(id).catch(err => {
    console.error('Error fetching book detail:', err);
    return null;
  });

  if (!novel) {
    notFound();
  }

  // 并行获取相关数据，避免瀑布请求
  const [related, authorBooks] = await Promise.all([
    getRelatedBooks(novel, 6).catch(() => []),
    getAuthorBooks(novel.author, novel.id, 6).catch(() => [])
  ]);

  novel.related = related;
  novel.authorBooks = authorBooks;

  return (
    <>
      <Navbar />
      <div className="container">
        <NovelDetail novel={novel} />
      </div>
    </>
  );
}
