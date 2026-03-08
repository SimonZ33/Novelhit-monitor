/**
 * UI/UX Pro Max 设计工具库
 */

/**
 * 根据字符串生成唯一的动态渐变背景样式
 * @param {string} text - 输入文本（通常为书籍标题）
 * @returns {object} React style object
 */
export function getGradientStyle(text = '') {
    // 简单的哈希算法生成颜色
    let hash = 0;
    for (let i = 0; i < text.length; i++) {
        hash = text.charCodeAt(i) + ((hash << 5) - hash);
    }

    // 生成两个色相，h1 为主色，h2 为辅助色
    const h1 = Math.abs(hash % 360);
    const h2 = (h1 + 40) % 360;

    return {
        background: `linear-gradient(135deg, hsl(${h1}, 70%, 65%), hsl(${h2}, 80%, 45%))`
    };
}
