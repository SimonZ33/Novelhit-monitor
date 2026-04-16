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
    allowedSorts: ['reviews', 'rating', 'date', 'trends_rise', 'trends_fall'], // Amazon 仅开放评论、评分、更新时间和趋势排序
    hiddenMetrics: ['reads', 'chapters'], // Amazon 隐藏阅读量和章节数
  },
  wattpad: {
    id: 'wattpad',
    name: 'Wattpad',
    shortName: 'WP',
    color: '#ff500a',
    primaryMetric: 'reads',
    defaultSort: 'reads',
    allowedSorts: ['reads', 'rating', 'chapters', 'date', 'trends_rise', 'trends_fall'],
  },
  epub: {
    id: 'epub',
    name: 'Epub',
    shortName: 'EP',
    color: '#3b82f6',
    primaryMetric: 'reads',
    defaultSort: 'reads',
    allowedSorts: ['reads', 'rating', 'chapters', 'date', 'trends_rise', 'trends_fall'],
  },
  galatea: {
    id: 'galatea',
    name: 'Galatea',
    shortName: 'GA',
    color: '#9333ea',
    primaryMetric: 'reads',
    defaultSort: 'reads',
    allowedSorts: ['reads', 'rating', 'chapters', 'date', 'trends_rise', 'trends_fall'],
  },
  goodnovel: {
    id: 'goodnovel',
    name: 'GoodNovel',
    shortName: 'GN',
    color: '#10b981',
    primaryMetric: 'reads',
    defaultSort: 'rank_order', // 1:1 还原，默认按 rank_order
    allowedSorts: ['rank_order', 'reads', 'rating', 'chapters', 'date', 'trends_rise', 'trends_fall'],
  },
  dreame: {
    id: 'dreame',
    name: 'Dreame',
    shortName: 'DR',
    color: '#ec4899',
    primaryMetric: 'reads',
    defaultSort: 'rank_order',
    allowedSorts: ['rank_order', 'reads', 'rating', 'chapters', 'date', 'trends_rise', 'trends_fall'],
  },
  joyread: {
    id: 'joyread',
    name: 'Joyread',
    shortName: 'JR',
    color: '#ef4444',
    primaryMetric: 'reads',
    defaultSort: 'reads',
    allowedSorts: ['reads', 'rating', 'chapters', 'date', 'trends_rise', 'trends_fall'],
  },
  moboreader: {
    id: 'moboreader',
    name: 'Moboreader',
    shortName: 'MR',
    color: '#06b6d4',
    primaryMetric: 'reads',
    defaultSort: 'rank_order',
    allowedSorts: ['rank_order', 'reads', 'rating', 'chapters', 'date', 'trends_rise', 'trends_fall'],
  },
  global: {
    id: 'global',
    name: 'Global',
    shortName: 'GL',
    color: '#f59e0b', // 亮黄色/琥珀色，更醒目
    primaryMetric: 'global_score',
    defaultSort: 'global_score',
    allowedSorts: ['global_score', 'reads', 'trends_rise'],
    isVirtual: true,
    icon: 'ranking', // 标识使用榜单图标
  },
};

// 排序选项
export const SORT_OPTIONS = [
  { value: 'reviews', label: 'Comments', t: 'filters.sortReviews' },
  { value: 'reads', label: 'Reads', t: 'filters.sortReads' },
  { value: 'rating', label: 'Rating', t: 'filters.sortRating' },
  { value: 'chapters', label: 'Chapters', t: 'filters.sortChapters' },
  { value: 'date', label: 'Updated Time', t: 'filters.sortDate' },
  { value: 'trends_rise', label: 'Rising Stars', t: 'filters.sortTrendsRise' },
  { value: 'trends_fall', label: 'Cooling Down', t: 'filters.sortTrendsFall' },
];

// 状态选项
export const STATUS_OPTIONS = [
  { value: 'all', label: 'All', t: 'filters.statusAll' },
  { value: 'completed', label: 'Completed', t: 'filters.statusCompleted' },
  { value: 'ongoing', label: 'Ongoing', t: 'filters.statusOngoing' },
];

// 时间筛选选项
export const TIME_OPTIONS = [
  { value: 'all', label: 'All Time', t: 'filters.timeAll' },
  { value: '24h', label: 'Last 24h', t: 'filters.time24h' },
  { value: '48h', label: 'Last 48h', t: 'filters.time48h' },
  { value: '3d', label: 'Last 3 Days', t: 'filters.time3d' },
  { value: '7d', label: 'Last 7 Days', t: 'filters.time7d' },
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
  epub: {
    genres: ['Categories'],
    types: {
      'Categories': [
        { id: 'Contemporary Romance', name: 'Contemporary Romance' },
        { id: 'Dark Erotica', name: 'Dark Erotica' },
        { id: 'Paranormal Romance', name: 'Paranormal Romance' },
        { id: 'Young Adult', name: 'Young Adult' },
        { id: 'Hottest Weekly', name: 'Hottest Weekly' },
        { id: 'Hottest Monthly', name: 'Hottest Monthly' },
      ]
    }
  },
  galatea: {
    genres: ['Categories'],
    types: {
      'Categories': [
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
        { id: 'Unwilling Mate Romance', name: 'Unwilling Mate Romance' },
        { id: 'Dark past', name: 'Dark past' },
      ]
    }
  },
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
        { id: 'Genres-Romance', name: 'Romance' },
        { id: 'Genres-Paranormal', name: 'Paranormal' },
        { id: 'Genres-Steamy Stories', name: 'Steamy Stories' },
        { id: 'Genres-YA Teenfiction', name: 'YA Teenfiction' },
        { id: 'Genres-New Adult', name: 'New Adult' },
        { id: 'Genres-Chick Lit', name: 'Chick Lit' },
      ],
      'Rankings': [
        { id: 'Rankings-Top Lists', name: 'Top Lists' },
        { id: 'Rankings-Best Sellers', name: 'Best Sellers' },
        { id: 'Rankings-Rising Stars', name: 'Rising Stars' },
        { id: 'Rankings-New Releases', name: 'New Releases' },
        { id: 'Rankings-Completed', name: 'Completed' },
        { id: 'Rankings-Must Reads', name: 'Must Reads' },
        { id: 'Rankings-Moon Ticket', name: 'Moon Ticket' },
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
        { id: 'Genres-Modern', name: 'Modern' },
        { id: 'Genres-Werewolf', name: 'Werewolf' },
        { id: 'Genres-Short stories', name: 'Short Stories' },
        { id: 'Genres-Romance', name: 'Romance' },
        { id: 'Genres-Billionaire', name: 'Billionaire' },
        { id: 'Genres-Mafia', name: 'Mafia' },
        { id: 'Genres-Young Adult', name: 'Young Adult' },
        { id: 'Genres-Fantasy', name: 'Fantasy' },
      ],
      'Rankings': [
        { id: 'Rankings-Most Sold', name: 'Most Sold' },
        { id: 'Rankings-Most Read', name: 'Most Read' },
        { id: 'Rankings-Most Tipped', name: 'Most Tipped' },
        { id: 'Rankings-New Arrivals', name: 'New Arrivals' },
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

// Tag 关键词映射，用于将前端的标准 Tag 转换为后端跨平台的模糊搜索词或关联标签
export const TAG_KEYWORDS = {
  'Cheating Romance': ['cheating', 'betrayal', 'affair', 'infidelity'],
  'Groveling Romance': ['groveling', 'regret', 'begging', 'second chance'],
  'Forbidden Romance': ['forbidden', 'taboo', 'stepbrother', 'age gap'],
  'Second Chance': ['second chance', 'divorce', 'reunion', 'ex-husband'],
  'Triangle Romance': ['triangle', 'two men', 'two alphas', 'love triangle'],
  'MC Romance': ['mc', 'biker', 'motorcycle', 'club'],
  'Mafia Romance': ['mafia', 'mob', 'cartel', 'don', 'boss'],
  'Dark Romance': ['dark', 'captive', 'kidnap', 'obsession', 'stalker'],
  'Sex Romance': ['sex', 'smut', 'erotica', 'steamy', 'hot'],
  'Enemies-to-lovers': ['enemies', 'enemy', 'hate to love', 'bully'],
  'Friends-to-lovers': ['friends', 'best friend', 'childhood'],
  'Fake love': ['fake', 'contract marriage', 'pretend marriage', 'arranged'],
  'Billionaire': ['billionaire', 'boss', 'ceo', 'rich', 'tycoon'],
  'Face-slapping': ['face-slapping', 'revenge', 'comeback', 'rejected'],
  'Age gap': ['age gap', 'older man', 'daddy', 'younger'],
  'Reborn/Rebirth': ['reborn', 'rebirth', 'transmigration', 'time travel'],
  'Forced marriage': ['forced marriage', 'arranged marriage', 'contract'],
  'LGBTQ+': ['lgbtq', 'gay', 'lesbian', 'bl', 'gl', 'boy love'],
  'Werewolf': ['werewolf', 'lycan', 'alpha', 'luna', 'mate', 'shifter', 'pack'],
  'New Adult/Contemporary': ['new adult', 'contemporary', 'college', 'modern'],
  'Short Stories': ['short story', 'novella', 'one shot', 'completed']
};
