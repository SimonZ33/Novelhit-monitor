'use client'

import { useState, useEffect } from 'react'

/**
 * 主题切换Hook 
 * 支持深色/浅色主题切换，自动持久化到localStorage
 */
export function useTheme() {
    const [theme, setTheme] = useState('dark')
    const [mounted, setMounted] = useState(false)

    // 初始化主题
    useEffect(() => {
        setMounted(true)
        const savedTheme = localStorage.getItem('theme') || 'dark'
        setTheme(savedTheme)
        document.documentElement.setAttribute('data-theme', savedTheme)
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
