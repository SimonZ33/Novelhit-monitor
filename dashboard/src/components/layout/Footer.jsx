'use client';

import React from 'react'
import { useLanguage } from '../../context/LanguageContext'
import { t } from '@/utils/locales'

export default function Footer() {
  const { language } = useLanguage();
  return (
    <footer
      style={{
        textAlign: 'center',
        padding: '32px 20px',
        color: 'var(--text-muted)',
        fontSize: '0.8rem',
        borderTop: '1px solid var(--border-glass)',
        marginTop: '40px'
      }}
    >
      <p>© 2026 {t('nav.brand', language)} - {t('footer.description', language)}</p>
      <p style={{ marginTop: '6px', fontSize: '0.7rem' }}>{t('footer.version', language)}</p>
    </footer>
  )
}
