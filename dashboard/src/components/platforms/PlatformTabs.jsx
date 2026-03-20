'use client';

import React, { useState } from 'react';
import Icons from '@/utils/icons';
import { PLATFORMS } from '@/utils/constants'
import { t } from '@/utils/locales'
import { useLanguage } from '../../context/LanguageContext'

/**
 * 平台图标组件 - 恢复“站点封面图”样式的彩色徽标
 */
function PlatformIcon({ platformId, shortName }) {
  const platform = PLATFORMS[platformId];
  const IconComponent = platform?.icon ? Icons[platform.icon] : null;

  return (
    <div className="platform-tab-icon" style={{ backgroundColor: platform?.color || `var(--${platformId}-color)` }}>
      {IconComponent ? <IconComponent size={14} /> : shortName}
    </div>
  )
}

export default function PlatformTabs({ currentPlatform, onPlatformChange, isMinimal }) {
  const { language } = useLanguage();
  const handleClick = (platformId) => {
    onPlatformChange(platformId)
  }

  return (
    <div className={`platform-tabs ${isMinimal ? 'minimal' : ''}`}>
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
  )
}
