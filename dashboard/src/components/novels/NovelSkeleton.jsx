'use client';

/**
 * 书籍卡片骨架屏 - 匹配 NovelCard 的视觉结构
 */
export function NovelSkeleton() {
    return (
        <div className="bg-white/5 border border-white/10 rounded-2xl overflow-hidden animate-pulse">
            <div className="aspect-[2/3] bg-white/5" />
            <div className="p-4 space-y-3">
                <div className="h-4 bg-white/10 rounded w-3/4" />
                <div className="h-3 bg-white/5 rounded w-1/2" />
                <div className="flex justify-between items-center pt-2">
                    <div className="h-3 bg-white/10 rounded w-1/4" />
                    <div className="h-3 bg-white/10 rounded w-1/4" />
                </div>
            </div>
        </div>
    );
}

/**
 * 详情页骨架屏
 */
export function DetailSkeleton() {
    return (
        <div className="container py-8 animate-pulse">
            <div className="flex flex-col md:flex-row gap-8">
                <div className="w-full md:w-64 lg:w-72 shrink-0">
                    <div className="aspect-[2/3] bg-white/5 rounded-3xl" />
                </div>
                <div className="flex-1 space-y-6">
                    <div className="h-10 bg-white/10 rounded-xl w-1/2" />
                    <div className="h-6 bg-white/5 rounded-lg w-1/4" />
                    <div className="flex gap-4">
                        <div className="h-20 bg-white/5 rounded-2xl flex-1" />
                        <div className="h-20 bg-white/5 rounded-2xl flex-1" />
                        <div className="h-20 bg-white/5 rounded-2xl flex-1" />
                    </div>
                    <div className="space-y-3">
                        <div className="h-4 bg-white/5 rounded w-full" />
                        <div className="h-4 bg-white/5 rounded w-full" />
                        <div className="h-4 bg-white/5 rounded w-3/4" />
                    </div>
                </div>
            </div>
        </div>
    );
}

export default function NovelGridSkeleton({ count = 12 }) {
    return (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6 gap-6">
            {Array.from({ length: count }).map((_, i) => (
                <NovelSkeleton key={i} />
            ))}
        </div>
    );
}
