/** @type {import('next').NextConfig} */
const nextConfig = {
  /* config options here */
  reactCompiler: true,

  // 图片优化配置
  images: {
    // 启用直接加载以解决代理或内网访问外部源的问题
    unoptimized: true,
    remotePatterns: [
      { protocol: 'https', hostname: '*.dreametech.com' },
      { protocol: 'https', hostname: 'files.dreame.com' },
      { protocol: 'https', hostname: '*.dreame.com' },
      { protocol: 'https', hostname: '*.goodnovel.com' },
      { protocol: 'https', hostname: 'img.novelhit.net' }, // GoodNovel CDN
      { protocol: 'https', hostname: '*.moboreader.net' },
      { protocol: 'https', hostname: '*.moboreader.com' },
      { protocol: 'https', hostname: '*.galatea.com' },
      { protocol: 'https', hostname: '*.wattpad.com' },
      { protocol: 'https', hostname: '*.media-amazon.com' },
      { protocol: 'https', hostname: '*.joyread.com' },
      { protocol: 'https', hostname: 'image.epub.pub' },
      { protocol: 'https', hostname: 'www.epub.pub' },
      {
        protocol: 'https',
        hostname: 'img.novelhit.monitor'
      }
    ],
    // 设置图片尺寸
    deviceSizes: [640, 750, 828, 1080, 1200],
    imageSizes: [16, 32, 48, 64, 96, 128, 256, 384],
    // 图片格式优化
    formats: ['image/webp'],
  },
};

export default nextConfig;
