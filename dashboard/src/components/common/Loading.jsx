'use client';

import { t } from '@/utils/locales'
import { useLanguage } from '../../context/LanguageContext'

export default function Loading() {
  const { language } = useLanguage();
  return (
    <div className="loading">
      <div className="loading-spinner"></div>
      <p>{t('common.loading', language)}...</p>
    </div>
  )
}
