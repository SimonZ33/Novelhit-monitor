import { Suspense } from 'react';
import dynamic from 'next/dynamic';
import { getBooks, getPlatforms } from '@/lib/data';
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

export default async function Home() {
  // 在服务器端获取初始数据
  // React.cache() 确保多次调用会被去重
  let initialBooks = { books: [], total: 0, limit: 30, offset: 0 };
  let platforms = {};

  try {
    const [booksRes, platformsRes] = await Promise.all([
      getBooks({ platform: 'amazon', sort: 'reads', limit: 30 }),
      getPlatforms()
    ]);
    initialBooks = booksRes;
    platforms = platformsRes;
  } catch (error) {
    console.error('Failed to fetch initial data for Home page:', error);
    // 即使失败也返回空数据结构，让客户端组件处理
  }

  return (
    <Suspense fallback={<Loading />}>
      <NovelBrowser
        initialBooks={initialBooks}
        initialPlatform="amazon"
      />
    </Suspense>
  );
}
