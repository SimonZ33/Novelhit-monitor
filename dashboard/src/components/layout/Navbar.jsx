'use client';

import Link from 'next/link'
import { useTheme } from '@/hooks/useTheme'
import Icons from '@/utils/icons'
import { t } from '@/utils/locales'
import { useLanguage } from '../../context/LanguageContext'
import PlatformTabs from '@/components/platforms/PlatformTabs'

export default function Navbar({ currentPlatform, onPlatformChange }) {
  const { theme, toggleTheme, mounted } = useTheme()
  const { language, toggleLanguage } = useLanguage()

  return (
    <nav className="navbar">
      <div className="navbar-container">
        <Link href="/" className="navbar-brand">
          <Icons.monitor size={24} />
          <span>{t('nav.brand', language)}</span>
        </Link>

        {onPlatformChange && (
          <PlatformTabs
            currentPlatform={currentPlatform}
            onPlatformChange={onPlatformChange}
            isMinimal={true}
          />
        )}

        <div className="navbar-actions">
          <button
            onClick={toggleLanguage}
            className="lang-toggle"
            title={language === 'en' ? '切换为中文' : 'Switch to English'}
          >
            {language === 'en' ? 'EN' : '中'}
          </button>

          <button
            onClick={toggleTheme}
            className="theme-toggle"
            title={theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
            aria-label="Toggle Theme"
          >
            {mounted && (theme === 'dark' ? <Icons.sun size={18} /> : <Icons.moon size={18} />)}
          </button>
        </div>
      </div>
    </nav>
  )
}
