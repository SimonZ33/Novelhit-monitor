'use client';

/**
 * 骨架屏组件 - 替代简单的 Loading 旋转动画
 * UI/UX Pro Max: 使用与卡片布局一致的骨架屏，减少 CLS 和视觉闪烁
 */
export default function SkeletonGrid({ count = 12 }) {
    return (
        <div className="novels-grid">
            {Array.from({ length: count }).map((_, i) => (
                <div key={i} className="skeleton-card" style={{ animationDelay: `${i * 0.05}s` }}>
                    <div className="skeleton-cover skeleton-pulse" />
                    <div className="skeleton-info">
                        <div className="skeleton-line skeleton-pulse" style={{ width: '85%', height: '14px' }} />
                        <div className="skeleton-line skeleton-pulse" style={{ width: '60%', height: '12px' }} />
                        <div className="skeleton-stats">
                            <div className="skeleton-line skeleton-pulse" style={{ width: '40%', height: '10px' }} />
                            <div className="skeleton-line skeleton-pulse" style={{ width: '30%', height: '10px' }} />
                        </div>
                    </div>
                </div>
            ))}
        </div>
    );
}
