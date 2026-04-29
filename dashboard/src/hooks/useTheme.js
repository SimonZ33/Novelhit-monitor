'use client'

import { startTransition, useEffect, useState } from 'react'

/**
 * 主题切换Hook 
 * 支持深色/浅色主题切换，自动持久化到localStorage
 */
export function useTheme() {
    const [theme, setTheme] = useState('dark')
    const [mounted, setMounted] = useState(false)

    // 初始化主题
    useEffect(() => {
        const savedTheme = localStorage.getItem('theme') || 'dark'
        document.documentElement.setAttribute('data-theme', savedTheme)

        startTransition(() => {
            setMounted(true)
            setTheme(savedTheme)
        })
    }, [])

    // 切换主题
    const toggleTheme = () => {
        const newTheme = theme === 'dark' ? 'light' : 'dark'
        setTheme(newTheme)
        localStorage.setItem('theme', newTheme)
        document.documentElement.setAttribute('data-theme', newTheme)
    }

    // 避免服务端渲染不匹配
    if (!mounted) {
        return { theme: 'dark', toggleTheme, mounted: false }
    }

    return { theme, toggleTheme, mounted: true }
}
