import { Suspense } from 'react';
import dynamic from 'next/dynamic';
import { getBooks, getPlatforms } from '@/lib/data';
import { PLATFORMS } from '@/utils/constants';
import Loading from '@/components/common/Loading';

/**
 * 主页 - Server Component with ISR
 * Vercel best practice: 
 * - 使用 Server Component 进行初始数据获取
 * - bundle-dynamic-imports: 使用 dynamic import 延迟加载客户端组件
 * - 更快的首屏加载 (FCP/LCP)
 * - 减少客户端 JavaScript bundle
 * - SEO 友好
 * - ISR: 每30分钟重新验证数据
 */

import NovelBrowser from '@/components/novels/NovelBrowser';

// ISR 配置：每30分钟重新验证一次主页数据
export const revalidate = 1800;

export default async function Home({ searchParams }) {
  // Next.js 15: searchParams 是一个 Promise，需要 await
  const params = await searchParams;
  
  // 从 URL 参数中提取初始抓取条件
  const platform = params.p || 'amazon';
  const tag = params.tag || params.cat || null;
  const dimension = params.tag ? '1' : '0';
  const sort = params.sort || (PLATFORMS[platform]?.defaultSort || 'reads');
  const status = params.status || 'all';
  const page = parseInt(params.page || '1');

  let initialBooks = { books: [], total: 0, limit: 30, offset: 0 };
  let platforms = {};

  try {
    const [booksRes, platformsRes] = await Promise.all([
      getBooks({ 
        platform: platform, 
        tag: tag, 
        dimension: dimension,
        sort: sort, 
        status: status,
        limit: 30,
        offset: (page - 1) * 30
      }),
      getPlatforms()
    ]);
    initialBooks = booksRes;
    platforms = platformsRes;
  } catch (error) {
    console.error('Failed to fetch initial data for Home page:', error);
  }

  return (
    <Suspense fallback={<Loading />}>
      <NovelBrowser
        initialBooks={initialBooks}
        initialPlatform={platform}
      />
    </Suspense>
  );
}
