/**
 * 常量定义
 */

// 平台配置
export const PLATFORMS = {
  amazon: {
    id: 'amazon',
    name: 'Amazon',
    shortName: 'AZ',
    color: '#ff9900',
    primaryMetric: 'reviews',
    defaultSort: 'reviews',
    allowedSorts: ['reviews', 'rating'], // Amazon 仅开放评论和评分排序
    hiddenMetrics: ['reads', 'chapters'], // Amazon 隐藏阅读量和章节数
  },
  wattpad: {
    id: 'wattpad',
    name: 'Wattpad',
    shortName: 'WP',
    color: '#ff500a',
    primaryMetric: 'reads',
    defaultSort: 'reads',
  },
  epub: {
    id: 'epub',
    name: 'Epub',
    shortName: 'EP',
    color: '#3b82f6',
    primaryMetric: 'reads',
    defaultSort: 'reads',
  },
  galatea: {
    id: 'galatea',
    name: 'Galatea',
    shortName: 'GA',
    color: '#9333ea',
    primaryMetric: 'reads',
    defaultSort: 'reads',
  },
  goodnovel: {
    id: 'goodnovel',
    name: 'GoodNovel',
    shortName: 'GN',
    color: '#10b981',
    primaryMetric: 'reads',
    defaultSort: 'rank_order', // 1:1 还原，默认按 rank_order
  },
  dreame: {
    id: 'dreame',
    name: 'Dreame',
    shortName: 'DR',
    color: '#ec4899',
    primaryMetric: 'reads',
    defaultSort: 'rank_order',
  },
  joyread: {
    id: 'joyread',
    name: 'Joyread',
    shortName: 'JR',
    color: '#ef4444',
    primaryMetric: 'reads',
    defaultSort: 'reads',
  },
  moboreader: {
    id: 'moboreader',
    name: 'Moboreader',
    shortName: 'MR',
    color: '#06b6d4',
    primaryMetric: 'reads',
    defaultSort: 'rank_order',
  },
};

// 排序选项
export const SORT_OPTIONS = [
  { value: 'reviews', label: 'Comments', t: 'filters.sortReviews' },
  { value: 'reads', label: 'Reads', t: 'filters.sortReads' },
  { value: 'rating', label: 'Rating', t: 'filters.sortRating' },
  { value: 'chapters', label: 'Chapters', t: 'filters.sortChapters' },
  { value: 'date', label: 'Updated Time', t: 'filters.sortDate' },
];

// 状态选项
export const STATUS_OPTIONS = [
  { value: 'all', label: 'All', t: 'filters.statusAll' },
  { value: 'completed', label: 'Completed', t: 'filters.statusCompleted' },
  { value: 'ongoing', label: 'Ongoing', t: 'filters.statusOngoing' },
];

// ============================================
//  平台官方分类 (支持层级结构)
// ============================================
export const PLATFORM_CATEGORIES = {
  amazon: {
    genres: ['Popular', 'New'],
    types: [
      { id: 'Romance', name: 'Romance' },
      { id: 'Bikers', name: 'Bikers' },
      { id: 'Romantic Comedy', name: 'Romantic Comedy' },
      { id: 'Contemporary', name: 'Contemporary' },
      { id: 'Second Chances', name: 'Second Chances' },
      { id: 'Forbidden Love', name: 'Forbidden Love' },
      { id: 'Alpha Males', name: 'Alpha Males' },
      { id: 'Billionaire Romance', name: 'Billionaire Romance' },
      { id: 'Enemies to Lovers', name: 'Enemies to Lovers' },
      { id: 'Paranormal Romance', name: 'Paranormal Romance' },
      { id: 'Werewolf&Shifters', name: 'Werewolf&Shifters' },
      { id: 'Mafia Romance', name: 'Mafia Romance' },
      { id: 'New adult & college', name: 'New adult & college' }
    ]
  },
  wattpad: {
    genres: ['Hot', 'New', 'Top 10 in the US'],
    types: [
      { id: 'Romance', name: 'Romance' },
      { id: 'Werewolf', name: 'Werewolf' },
      { id: 'New Adult', name: 'New Adult' },
      { id: 'Short Story', name: 'Short Story' },
      { id: 'Teen Fiction', name: 'Teen Fiction' },
      { id: 'Contemporary Lit', name: 'Contemporary Lit' }
    ]
  },
  epub: [
    { id: 'Contemporary Romance', name: 'Contemporary Romance' },
    { id: 'Dark Erotica', name: 'Dark Erotica' },
    { id: 'Paranormal Romance', name: 'Paranormal Romance' },
    { id: 'Young Adult', name: 'Young Adult' },
    { id: 'Hottest Weekly', name: 'Hottest Weekly' },
    { id: 'Hottest Monthly', name: 'Hottest Monthly' },
  ],
  galatea: [
    { id: 'New Release', name: 'New Release' },
    { id: 'Erotic One Shots', name: 'Erotic One Shots' },
    { id: 'Erotic Romance Novels', name: 'Erotic Romance Novels' },
    { id: 'Adult Romance Books', name: 'Adult Romance Books' },
    { id: 'Age Gap', name: 'Age Gap' },
    { id: 'Arranged marriage', name: 'Arranged marriage' },
    { id: 'Bully romance', name: 'Bully romance' },
    { id: 'Enemies-to-lovers', name: 'Enemies-to-lovers' },
    { id: 'Friends-to-lovers', name: 'Friends-to-lovers' },
    { id: 'Fake dating', name: 'Fake dating' },
    { id: 'Rejected mate', name: 'Rejected mate' },
    { id: 'Forbidden romance', name: 'Forbidden romance' },
    { id: 'Forced proximity', name: 'Forced proximity' },
    { id: 'Second chances', name: 'Second chances' },
    { id: 'MC', name: 'MC' },
    { id: 'Billionaire', name: 'Billionaire' },
    { id: 'CEO&Boss', name: 'CEO&Boss' },
    { id: 'Mafia', name: 'Mafia' },
    { id: 'Werewolf&shifters', name: 'Werewolf&shifters' },
    { id: 'unwilling mate', name: 'unwilling mate' },
    { id: 'Dark past', name: 'Dark past' },
  ],
  goodnovel: {
    genres: ['Novels', 'Short Stories', 'Rankings'],
    types: {
      'Novels': [
        { id: 'Romance', name: 'Romance' },
        { id: 'Werewolf', name: 'Werewolf' },
        { id: 'Mafia', name: 'Mafia' },
        { id: 'Urban', name: 'Urban' },
        { id: 'YA/TEEN', name: 'YA/TEEN' },
        { id: 'Paranormal', name: 'Paranormal' },
      ],
      'Short Stories': [
        { id: 'Romance', name: 'Romance' },
        { id: 'Werewolf', name: 'Werewolf' },
        { id: 'Mafia', name: 'Mafia' },
        { id: 'Campus', name: 'Campus' },
        { id: 'Steamy', name: 'Steamy' },
      ],
      'Rankings': [
        { id: 'Werewolf', name: 'Werewolf' },
        { id: 'Romance', name: 'Romance' },
        { id: 'CEO', name: 'CEO' },
        { id: 'Marriage', name: 'Marriage' },
        { id: 'Paranormal', name: 'Paranormal' },
        { id: 'Youth', name: 'Youth' },
        { id: 'Erotica', name: 'Erotica' },
      ]
    }
  },
  dreame: {
    genres: ['Genres', 'Rankings'],
    types: {
      'Genres': [
        { id: 'Romance', name: 'Romance' },
        { id: 'Paranormal', name: 'Paranormal' },
        { id: 'Steamy Stories', name: 'Steamy Stories' },
        { id: 'YA Teenfiction', name: 'YA Teenfiction' },
        { id: 'New Adult', name: 'New Adult' },
        { id: 'Chick Lit', name: 'Chick Lit' },
      ],
      'Rankings': [
        { id: 'Moon Ticket', name: 'Moon Ticket' },
        { id: 'Best Sellers', name: 'Best Sellers' },
        { id: 'Rising Stars', name: 'Rising Stars' },
        { id: 'New Releases', name: 'New Releases' },
        { id: 'Completed', name: 'Completed' },
        { id: 'Must Reads', name: 'Must Reads' },
      ]
    }
  },
  joyread: {
    genres: ['Genres'],
    types: {
      'Genres': [
        { id: 'Werewolf', name: 'Werewolf' },
        { id: 'Billionaire', name: 'Billionaire' },
        { id: 'Contemporary', name: 'Contemporary' },
        { id: 'Dark Romance', name: 'Dark Romance' },
        { id: 'Rebirth', name: 'Rebirth' },
        { id: 'Mafia', name: 'Mafia' },
        { id: 'Young Adult', name: 'Young Adult' },
        { id: 'New Adult', name: 'New Adult' },
        { id: 'Short Stories', name: 'Short Stories' },
      ]
    }
  },
  moboreader: {
    genres: ['Genres', 'Rankings'],
    types: {
      'Genres': [
        { id: 'Modern', name: 'Modern' },
        { id: 'Werewolf', name: 'Werewolf' },
        { id: 'Short stories', name: 'Short stories' },
        { id: 'Romance', name: 'Romance' },
        { id: 'Billionaire', name: 'Billionaire' },
        { id: 'Mafia', name: 'Mafia' },
        { id: 'Young Adult', name: 'Young Adult' },
      ],
      'Rankings': [
        { id: 'Most Sold', name: 'Most Sold' },
        { id: 'Most Read', name: 'Most Read' },
        { id: 'Most Tipped', name: 'Most Tipped' },
      ],
      'time_filters': ['Daily', 'Weekly', 'Monthly']
    }
  },
};

// ============================================
//  通用 Tag (维度 1) — 全部 21 个
// ============================================
export const COMMON_TAGS = [
  { id: 'Cheating Romance', name: 'Cheating Romance' },
  { id: 'Groveling Romance', name: 'Groveling Romance' },
  { id: 'Forbidden Romance', name: 'Forbidden Romance' },
  { id: 'Second Chance', name: 'Second Chance' },
  { id: 'Triangle Romance', name: 'Triangle Romance' },
  { id: 'MC Romance', name: 'MC Romance' },
  { id: 'Mafia Romance', name: 'Mafia Romance' },
  { id: 'Dark Romance', name: 'Dark Romance' },
  { id: 'Sex Romance', name: 'Sex Romance' },
  { id: 'Enemies-to-lovers', name: 'Enemies-to-Lovers' },
  { id: 'Friends-to-lovers', name: 'Friends-to-Lovers' },
  { id: 'Fake love', name: 'Fake Love' },
  { id: 'Billionaire', name: 'Billionaire' },
  { id: 'Face-slapping', name: 'Face-slapping' },
  { id: 'Age gap', name: 'Age Gap' },
  { id: 'Reborn/Rebirth', name: 'Reborn/Rebirth' },
  { id: 'Forced marriage', name: 'Forced Marriage' },
  { id: 'LGBTQ+', name: 'LGBTQ+' },
  { id: 'Werewolf', name: 'Werewolf' },
  { id: 'New Adult/Contemporary', name: 'New Adult/Contemporary' },
  { id: 'Short Stories', name: 'Short Stories' },
];

// 分页
export const PAGE_SIZE = 30;
