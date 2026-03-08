'use client';

import React, { useState } from 'react';
import { PLATFORMS } from '@/utils/constants'
import { t } from '@/utils/locales'
import { useLanguage } from '../../context/LanguageContext'

/**
 * 平台图标组件 - 恢复“站点封面图”样式的彩色徽标
 */
function PlatformIcon({ platformId, shortName }) {
  // 渲染带有站点缩写和对应背景色的徽标块
  return (
    <div className="platform-tab-icon" style={{ backgroundColor: `var(--${platformId}-color)` }}>
      {shortName}
    </div>
  )
}

export default function PlatformTabs({ currentPlatform, onPlatformChange }) {
  const { language } = useLanguage();
  const handleClick = (platformId) => {
    onPlatformChange(platformId)
  }

  return (
    <div className="platform-tabs-wrapper">
      <div className="platform-tabs">
        {Object.values(PLATFORMS).map((platform) => (
          <button
            key={platform.id}
            className={`platform-tab ${currentPlatform === platform.id ? 'active' : ''}`}
            onClick={() => handleClick(platform.id)}
            data-platform={platform.id}
            style={{ '--platform-color': platform.color }}
          >
            <PlatformIcon platformId={platform.id} shortName={platform.shortName} />
            <span className="platform-name">{t(`platforms.${platform.id}`, language) || platform.name}</span>
          </button>
        ))}
      </div>
    </div>
  )
}
