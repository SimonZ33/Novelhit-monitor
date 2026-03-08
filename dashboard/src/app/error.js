'use client';

import { useEffect } from 'react';

/**
 * Next.js 全局错误处理组件
 */
export default function Error({ error, reset }) {
    useEffect(() => {
        // 可以在这里将错误记录到 Sentry 等日志系统
        console.error('Unhandled Application Error:', error);
    }, [error]);

    return (
        <div className="flex flex-col items-center justify-center min-h-[60vh] px-4 text-center">
            <div className="p-8 bg-white/5 backdrop-blur-xl border border-white/10 rounded-3xl shadow-2xl max-w-md">
                <div className="w-16 h-16 bg-red-500/20 text-red-500 rounded-2xl flex items-center justify-center mx-auto mb-6">
                    <svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <circle cx="12" cy="12" r="10" /><line x1="12" y1="8" x2="12" y2="12" /><line x1="12" y1="16" x2="12.01" y2="16" />
                    </svg>
                </div>

                <h2 className="text-2xl font-bold text-white mb-2">出错了</h2>
                <p className="text-slate-400 mb-8">
                    应用遇到了一个意外错误。这通常是由于网络抖动或服务暂时不可用引起的。
                </p>

                <div className="flex gap-4 justify-center">
                    <button
                        onClick={() => window.location.href = '/'}
                        className="px-6 py-2 bg-white/10 hover:bg-white/20 text-white rounded-xl transition-all"
                    >
                        返回首页
                    </button>
                    <button
                        onClick={reset}
                        className="px-6 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-xl font-medium shadow-lg shadow-blue-600/20 transition-all"
                    >
                        重试
                    </button>
                </div>

                {process.env.NODE_ENV === 'development' && (
                    <div className="mt-8 p-4 bg-black/40 rounded-xl text-left overflow-auto max-h-40">
                        <code className="text-xs text-red-400 font-mono">
                            {error?.message || '未知错误'}
                            {error?.digest && <div className="mt-1 text-slate-500 italic">Digest: {error.digest}</div>}
                        </code>
                    </div>
                )}
            </div>
        </div>
    );
}
