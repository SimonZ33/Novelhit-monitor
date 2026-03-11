'use client'

import Link from 'next/link'
import Icons from '@/utils/icons'
import Navbar from '@/components/layout/Navbar'

/**
 * 404错误页面
 */
export default function NotFound() {
    return (
        <>
            <Navbar />
            <div style={{
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                justifyContent: 'center',
                minHeight: '60vh',
                padding: '2rem',
                textAlign: 'center'
            }}>
                <div style={{
                    fontSize: '6rem',
                    fontWeight: 'bold',
                    background: 'var(--primary-gradient)',
                    WebkitBackgroundClip: 'text',
                    WebkitTextFillColor: 'transparent',
                    backgroundClip: 'text',
                    marginBottom: '1rem'
                }}>
                    404
                </div>

                <h1 style={{
                    fontSize: '2rem',
                    fontWeight: '600',
                    marginBottom: '1rem',
                    color: 'var(--text-primary)'
                }}>
                    页面未找到
                </h1>

                <p style={{
                    fontSize: '1.125rem',
                    color: 'var(--text-secondary)',
                    marginBottom: '2rem',
                    maxWidth: '500px'
                }}>
                    抱歉，您访问的页面不存在或已被移除。
                </p>

                <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap', justifyContent: 'center' }}>
                    <Link
                        href="/"
                        className="btn btn-primary"
                        style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '0.5rem',
                            padding: '0.75rem 1.5rem',
                            fontSize: '1rem',
                            fontWeight: '500',
                            borderRadius: '0.5rem',
                            textDecoration: 'none',
                            background: 'var(--primary-gradient)',
                            color: 'white',
                            transition: 'transform 0.2s ease'
                        }}
                        onMouseEnter={(e) => e.currentTarget.style.transform = 'translateY(-2px)'}
                        onMouseLeave={(e) => e.currentTarget.style.transform = 'translateY(0)'}
                    >
                        <Icons.back size={18} />
                        返回首页
                    </Link>

                    <button
                        onClick={() => window.history.back()}
                        className="btn btn-secondary"
                        style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '0.5rem',
                            padding: '0.75rem 1.5rem',
                            fontSize: '1rem',
                            fontWeight: '500',
                            borderRadius: '0.5rem',
                            background: 'var(--bg-card)',
                            border: '1px solid var(--border-glass)',
                            color: 'var(--text-primary)',
                            cursor: 'pointer',
                            transition: 'all 0.2s ease'
                        }}
                        onMouseEnter={(e) => {
                            e.currentTarget.style.background = 'var(--bg-card-hover)'
                            e.currentTarget.style.borderColor = 'var(--border-hover)'
                        }}
                        onMouseLeave={(e) => {
                            e.currentTarget.style.background = 'var(--bg-card)'
                            e.currentTarget.style.borderColor = 'var(--border-glass)'
                        }}
                    >
                        返回上一页
                    </button>
                </div>

                <div style={{
                    marginTop: '3rem',
                    opacity: 0.5
                }}>
                    <Icons.book size={80} />
                </div>
            </div>
        </>
    )
}
