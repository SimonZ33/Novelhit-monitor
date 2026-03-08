/** @type {import('next').NextConfig} */
const nextConfig = {
  /* config options here */
  reactCompiler: true,

  // 图片优化配置
  images: {
    // 禁用优化以解决“resolved to private ip”错误（常见于使用代理的环境）
    unoptimized: true,
    remotePatterns: [
      {
        protocol: 'https',
        hostname: '**',
      },
      {
        protocol: 'http',
        hostname: '**',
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
