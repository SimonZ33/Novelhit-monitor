/**
 * 判断封面 URL 是否有效（排除 placeholder 和空值）
 */
export function isValidCover(url) {
  if (!url) return false;
  const lowerUrl = url.toLowerCase();
  if (lowerUrl.includes('placeholder')) return false;
  if (lowerUrl.includes('nocover')) return false;
  if (lowerUrl.includes('no-cover')) return false;
  if (lowerUrl.includes('default')) return false;
  if (url.startsWith('data:')) return false;
  return true;
}
