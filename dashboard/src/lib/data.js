import { cache } from 'react';
import { pool } from './db';
import { TAG_KEYWORDS } from '@/utils/constants';

// 全局连接池错误处理器，防止意外崩溃
pool.on('error', (err) => {
    console.error('Unexpected error on idle database client:', err);
});

/**
 * 带有重试机制的数据库查询助手
 */
async function safeQuery(text, params, retries = 2) {
    for (let i = 0; i <= retries; i++) {
        try {
            return await pool.query(text, params);
        } catch (err) {
            // 增强错误判定：ErrorEvent、WebSocket 异常、或者任何表现为非标准的错误对象
            const errorString = String(err);
            const isNetworkError =
                err.name === 'ErrorEvent' ||
                err.message?.includes('fetch failed') ||
                err.message?.includes('Socket') ||
                err.message?.includes('Connection') ||
                errorString.includes('ErrorEvent');

            if (i < retries && isNetworkError) {
                const delay = Math.pow(2, i) * 600; // 稍微增加初始延迟
                console.warn(`Database query failure detected (${errorString}). Retrying ${i + 1}/${retries} in ${delay}ms...`);
                await new Promise(resolve => setTimeout(resolve, delay));
                continue;
            }

            // 如果重试失败，记录更详细的堆栈信息
            console.error(`Database query failed after ${i} retries. Query: ${text.substring(0, 100)}...`, err);
            throw err;
        }
    }
}

/**
 * 格式化书籍数据以适配前端模型
 */
export function formatNovel(row) {
    return {
        id: row.id,
        title: row.title,
        author: row.author || 'Unknown',
        cover: row.cover_url || null,
        reads: row.reads || 0,
        chapters: row.chapters || 0,
        rating: row.rating ? parseFloat(row.rating) : 0.0,
        reviews: row.review_count || 0,
        votes: row.votes || 0,
        status: row.status || 'Unknown',
        isCompleted: row.is_completed || false,
        synopsis: (row.description || '').trim(),
        tags: row.standard_tags || [],
        originalTags: row.original_tags || [],
        series: row.series || '',
        publisher: row.publisher || '',
        publication_date: row.publication_date || '',
        publishDate: (() => {
            const rawDate = row.publication_date;
            if (rawDate) {
                const parsed = new Date(rawDate);
                if (!isNaN(parsed.getTime())) {
                    return parsed.toISOString().split('T')[0];
                }
                return rawDate;
            }
            return '';
        })(),
        updatedAt: row.updated_at ? new Date(row.updated_at).toISOString() : null,
        trendRate: row.trend_rate !== undefined && row.trend_rate !== null ? parseFloat(row.trend_rate) : 0,
        scrapedAt: row.scraped_at ? new Date(row.scraped_at).toISOString() : null,
        platform: row.platform,
        category: row.category,
        rank_order: row.rank_order || 0,
        wordCount: row.word_count || 0,
        external_id: row.external_id || null, // 新增：保存原始排名序号
        url: row.book_url || '',
        globalScore: row.global_score ? Math.round(parseFloat(row.global_score) * 10) / 10 : null,
        rankScore: row.rank_score ? Math.round(parseFloat(row.rank_score) * 10) / 10 : 0,
        trendScore: row.trend_score ? Math.round(parseFloat(row.trend_score) * 10) / 10 : 0,
        platformScore: row.platform_score ? Math.round(parseFloat(row.platform_score) * 10) / 10 : 0,
        platformRanks: row.platform_ranks || null,
        platformCount: row.platform_count || 1,
        originPlatform: row.origin_platform || null
    };
}

/**
 * 获取所有平台信息
 * 使用 React.cache() 在单个请求中去重
 */
export const getPlatforms = cache(async () => {
    const platforms = {
        amazon: { id: 'amazon', name: 'Amazon', shortName: 'AZ', color: '#ff9900' },
        wattpad: { id: 'wattpad', name: 'Wattpad', shortName: 'WP', color: '#ff500a' },
        epub: { id: 'epub', name: 'Epub', shortName: 'EP', color: '#3b82f6' },
        galatea: { id: 'galatea', name: 'Galatea', shortName: 'GA', color: '#9333ea' },
        goodnovel: { id: 'goodnovel', name: 'GoodNovel', shortName: 'GN', color: '#10b981' },
        dreame: { id: 'dreame', name: 'Dreame', shortName: 'DR', color: '#ec4899' },
        joyread: { id: 'joyread', name: 'Joyread', shortName: 'JR', color: '#ef4444' },
        moboreader: { id: 'moboreader', name: 'Moboreader', shortName: 'MR', color: '#06b6d4' },
        global: { id: 'global', name: 'Global', shortName: 'GL', color: '#6366f1' }
    };

    const countsRes = await safeQuery(`
    SELECT platform, COUNT(*) as count 
    FROM books 
    GROUP BY platform
  `);
    const counts = countsRes.rows;

    counts.forEach(row => {
        if (platforms[row.platform]) {
            platforms[row.platform].novelCount = parseInt(row.count);
        }
    });

    Object.keys(platforms).forEach(key => {
        if (platforms[key].novelCount === undefined) {
            platforms[key].novelCount = 0;
        }
    });

    return platforms;
});

/**
 * 获取书籍列表
 * 使用 React.cache() 为相同参数的请求去重
 * 优化：使用 Pool 进行动态查询，避免 Neon 标签嵌套限制
 */
export const getBooks = cache(async (params = {}) => {
    const {
        platform,
        tag,
        type,
        dimension,
        status,
        updatedWithin, // 新增：时间跨度过滤
        sort = '',
        order,
        limit = 50,
        offset = 0
    } = params;

    // 手动构建查询条件以适配 Pool
    let whereParts = [];
    let queryValues = [];

    if (platform) {
        queryValues.push(platform);
        whereParts.push(`b.platform = $${queryValues.length}`);
    }

    // 更新：状态筛选现在支持全平台模式
    if (status && status !== 'all') {
        if (status === 'completed') {
            whereParts.push(`(b.is_completed = true OR b.status = 'Completed')`);
        } else if (status === 'ongoing') {
            whereParts.push(`((b.is_completed = false AND b.status != 'Completed') OR b.status = 'Ongoing')`);
        }
    }

    // 时间跨度过滤逻辑 (统一 7天规则)
    if (updatedWithin && updatedWithin !== 'all') {
        if (updatedWithin === '24h') {
            whereParts.push(`b.updated_at >= NOW() - INTERVAL '24 hours'`);
        } else if (updatedWithin === '48h') {
            whereParts.push(`b.updated_at >= NOW() - INTERVAL '48 hours'`);
        } else if (updatedWithin === '3d') {
            whereParts.push(`b.updated_at >= NOW() - INTERVAL '3 days'`);
        } else if (updatedWithin === '7d') {
            whereParts.push(`b.updated_at >= NOW() - INTERVAL '7 days'`);
        }
    }

    // --- Amazon Specific Filter ---
    // Optimization: In trends mode, we allow books with fewer reviews to show potential
    if (platform === 'amazon' && !String(sort).startsWith('trends_')) {
        whereParts.push(`b.review_count >= 100`);
    }

    if (tag || (platform === 'amazon' && dimension === '0')) {
        let tagPattern = tag ? `%${tag}%` : null;

        if (platform === 'amazon' && dimension === '0') {
                if (tag) {
                    // Simplified matching for Amazon: Type + Genre combinations
                    // Support split keyword matching (e.g., "Popular Romance" -> %Popular% AND %Romance%)
                    const parts = tag.split(/[ \-]/).filter(p => p.length > 0);
                    const conditions = parts.map((_, i) => `b.category ILIKE $${queryValues.length + i + 1}`);
                    whereParts.push(`(${conditions.join(' AND ')})`);
                    parts.forEach(p => queryValues.push(`%${p}%`));
                } else {
                // Total ALL for Amazon: Match anything with Popular or New
                whereParts.push(`(b.category ILIKE '%Popular%' OR b.category ILIKE '%New%')`);
            }
        } else if (tag) {
            // dimension === '1' (Trans-platform Tags) or general category/standard_tags search
            if (dimension === '1') {
                // 1. Precise Match standard_tags
                let tagConditions = [`EXISTS (SELECT 1 FROM unnest(standard_tags) t WHERE t ILIKE $${queryValues.length + 1})`];
                queryValues.push(tagPattern);

                // 2. Keyword Fuzzy Match (title, description, category)
                if (TAG_KEYWORDS[tag]) {
                    const keywords = TAG_KEYWORDS[tag];
                    keywords.forEach(keyword => {
                        queryValues.push(`%${keyword}%`);
                        const idx = queryValues.length;
                        tagConditions.push(`title ILIKE $${idx}`);
                        tagConditions.push(`description ILIKE $${idx}`);
                        tagConditions.push(`category ILIKE $${idx}`);
                    });
                }

                whereParts.push(`(${tagConditions.join(' OR ')})`);
            } else {
                // For GoodNovel/Wattpad/epub/galatea/etc.
                // If tag contains hyphen or space, it's likely a full category string
                const hasSeparator = tag.includes('-') || tag.includes(' ');
                const isBigCategoryOnly = [
                    'Novels', 'Short Stories', 'Rankings', 'Ranking', 'Hot', 'New', 
                    'Genres', 'Categories', 'Top 10 in the US', 'Top 10', 'Hottest',
                    'Most Sold', 'Most Read', 'Most Tipped'
                ].includes(tag);
                
                if (isBigCategoryOnly && !hasSeparator) {
                    if (tag === 'Genres') {
                        // 🛡️ 跨平台 Genres 大分类兼容处理
                        // Joyread/Moboreader/Wattpad/Epub -> Genres-
                        // GoodNovel -> Novels- 或 Short Stories-
                        whereParts.push(`(category ILIKE 'Genres-%' OR category ILIKE 'Novels-%' OR category ILIKE 'Short Stories-%')`);
                    } else if (tag === 'Categories' && (platform === 'epub' || platform === 'galatea')) {
                        // For epub/galatea: 'Categories' represents the entire platform, don't filter by it
                    } else {
                        // For Rankings/Ranking, normalize to match database
                        const searchTag = (tag === 'Ranking') ? 'Rankings' : tag;
                        // For parent items, match as prefix or suffix
                        // Wattpad has 'Type Hot', GoodNovel has 'Short Stories-Type'
                        queryValues.push(searchTag);
                        const idx = queryValues.length;
                        whereParts.push(`(category ILIKE $${idx} || '%' OR category ILIKE '%' || $${idx})`);
                    }
                } else {
                    // Precise match for category or matching standard_tags
                    // 🛡️ 修复：支持完整 category 字符串匹配（如 Genres-Romance, Rankings-Most Read）
                    // 同时使用 ILIKE 前缀匹配覆盖带时间维度的子格式（如 Rankings-Most Read-Daily）
                    queryValues.push(tag);
                    const tagIdx = queryValues.length;
                    queryValues.push(`${tag}%`);
                    const prefixIdx = queryValues.length;
                    whereParts.push(`(b.category = $${tagIdx} OR b.category ILIKE $${tagIdx} OR b.category ILIKE $${prefixIdx} OR EXISTS (SELECT 1 FROM unnest(b.standard_tags) t WHERE t ILIKE $${tagIdx}))`);
                }
            }
        }
    }

    // --- Platform Specific Logic & Sorting Rules ---
    let defaultSortField = 'reads';
    let defaultSortOrder = 'DESC';

    if (platform === 'amazon') {
        defaultSortField = 'reviews';
        defaultSortOrder = 'DESC';
        // Amazon sub-categories: "Romance Popular" -> ILIKE '%Popular%' AND ILIKE '%Romance%'
        if (type && type.includes(' ')) {
            const parts = type.split(' ');
            const conditions = parts.map((_, i) => `b.category ILIKE $${queryValues.length + i + 1}`);
            whereParts.push(`(${conditions.join(' AND ')})`);
            parts.forEach(p => queryValues.push(`%${p}%`));
        } else if (type) {
            whereParts.push(`b.category ILIKE $${queryValues.length + 1}`);
            queryValues.push(`%${type}%`);
        }
    } else if (platform !== 'amazon') {
    // Rankings logic: Use rank_order (physical position) for sorting
    const tagLower = (tag || '').toLowerCase();
    const typeLower = (type || '').toLowerCase();
    
    const isRankings = tagLower.includes('ranking') || 
                      typeLower.includes('ranking') ||
                      tagLower.includes('novel-ranking') ||
                      tagLower.includes('genres-ranking') ||
                      tagLower.includes('most read') || 
                      tagLower.includes('most sold') || 
                      tagLower.includes('most tipped') ||
                      tagLower.includes('top 10') ||
                      tagLower.includes('hottest') ||
                      tagLower.includes('hot') ||
                      tagLower.includes('popular') ||
                      tagLower.includes('top rated') ||
                      typeLower.includes('hottest') ||
                      typeLower.includes('popular') ||
                      typeLower.includes('top rated');

    if (isRankings) {
            defaultSortField = 'rank_order';
            defaultSortOrder = 'ASC';
        } else {
            defaultSortField = 'reads';
            defaultSortOrder = 'DESC';
        }
    }



    let effectiveSortField = defaultSortField;
    let effectiveSortOrder = defaultSortOrder;

    // 特殊逻辑：如果是排行榜分类，且有 platform，则强制使用 rank_order 排序
    // 这样可以避免 URL 中默认带的 sort=reads 覆盖了榜单原始序号
    const isExplicitSort = params.sort && params.sort !== '' && params.sort !== 'reads';
    
    if (defaultSortField === 'rank_order' && !isExplicitSort) {
        effectiveSortField = 'rank_order';
        effectiveSortOrder = 'ASC';
    } else if (sort === 'reads') {
        effectiveSortField = 'reads';
        effectiveSortOrder = 'DESC';
    } else if (sort === 'trends_rise') {
        effectiveSortField = 'trend_rate';
        effectiveSortOrder = 'DESC';
    } else if (sort === 'trends_fall') {
        effectiveSortField = 'trend_rate';
        effectiveSortOrder = 'ASC';
    } else if (sort === 'reviews' || sort === 'comments') {
        effectiveSortField = 'review_count';
        effectiveSortOrder = 'DESC';
    } else if (sort === 'rating') {
        effectiveSortField = 'rating';
        effectiveSortOrder = 'DESC';
    } else if (sort === 'chapters') {
        effectiveSortField = 'chapters';
        effectiveSortOrder = 'DESC';
    } else if (sort === 'date') {
        effectiveSortField = 'updated_at';
        effectiveSortOrder = 'DESC';
    } else if (sort === 'rank_order') {
        effectiveSortField = 'rank_order';
        effectiveSortOrder = 'ASC';
    }

    // Special override: If it's a Ranking category but user explicitly chose a sort like 'Rating'
    // We honor the user choice, otherwise default to Rankings (rank_order ASC)
    if (!sort) {
        effectiveSortField = defaultSortField;
        effectiveSortOrder = defaultSortOrder;
    }

    if (order === 'asc' || order === 'desc') {
        effectiveSortOrder = order.toUpperCase();
    }

    // --- Global Aggregation Mode ---
    if (platform === 'global') {
        const globalDataQuery = `
            WITH normalized_books AS (
                SELECT 
                    id, platform, title, author, cover_url, reads, rating, review_count, trend_rate, rank_order,
                    normalized_title as norm_title,
                    normalized_author as norm_author
                FROM books
            ),
            aggregated AS (
                SELECT 
                    MIN(id) as id,
                    'global' as platform,
                    MIN(platform) as origin_platform,
                    'Global Rankings' as category,
                    norm_title,
                    norm_author,
                    MIN(title) as title,
                    MIN(author) as author,
                    MIN(cover_url) FILTER (WHERE cover_url IS NOT NULL AND cover_url != '') as cover_url,
                    SUM(reads) as reads,
                    AVG(rating) as rating,
                    SUM(review_count) as review_count,
                    MAX(trend_rate) as trend_rate,
                    COUNT(DISTINCT platform) as platform_count,
                    JSON_AGG(JSON_BUILD_OBJECT('p', platform, 'r', rank_order)) as platform_ranks,
                    -- 分项得分计算 (用于前端拆解)
                    (100 - COALESCE(MIN(NULLIF(rank_order, 0)), 100)) as rank_score,
                    LEAST(MAX(trend_rate) * 10, 100) as trend_score, 
                    ((COUNT(DISTINCT platform) - 1) * 20) as platform_score,
                    -- Global Score 总分汇总
                    (100 - COALESCE(MIN(NULLIF(rank_order, 0)), 100)) + 
                    LEAST(MAX(trend_rate) * 10, 100) + 
                    ((COUNT(DISTINCT platform) - 1) * 20) as global_score
                FROM normalized_books
                GROUP BY norm_title, norm_author
            )
            SELECT * FROM aggregated
            ORDER BY global_score DESC
            LIMIT $1 OFFSET $2
        `;
        
        const globalRes = await safeQuery(globalDataQuery, [limit, offset]);
        const globalCountRes = await safeQuery(`
            SELECT COUNT(*)
            FROM (
                SELECT normalized_title, normalized_author
                FROM books
                GROUP BY normalized_title, normalized_author
            ) grouped_books
        `, []);

        const books = globalRes.rows.map(formatNovel);

        return {
            books,
            total: parseInt(globalCountRes.rows[0].count),
            limit,
            offset
        };
    }

    // --- 动态趋势计算逻辑驱动 ---
    const intervalMap = {
        '24h': '24 hours',
        '48h': '48 hours',
        '3d': '3 days',
        '7d': '7 days'
    };
    const selectedInterval = intervalMap[updatedWithin];
    const isTrendsSort = String(sort || '').startsWith('trends_');

    // --- 核心查询构建 ---
    // 只有在明确处于排行榜模式且有 platform/tag 数据支撑时，才切换到关联查询 (r.category)
    // 额外检查：只有特定平台强制使用 book_rankings 表进行精确的时序排名追溯
    const platformSupportsRankingsTable = ['wattpad', 'goodnovel', 'moboreader', 'joyread', 'epub', 'galatea'].includes(platform);
    // 🛡️ 修复：isRankingsMode 只依据 tag 内容判断，不再因 defaultSort=rank_order 误触发
    // 原 effectiveSortField === 'rank_order' 条件会把 Dreame Genres 也判为 Rankings 模式
    // 导致 JOIN book_rankings，而 Genres 数据不在 book_rankings 表里，返回 0 条
    // dreame 暂时排除：其 book_rankings 为空（历史数据只在 books 表），下次爬虫跑后自动补全
    const isRankingCategoryTag = tag && (
        tag.toLowerCase().includes('rank') ||
        tag.toLowerCase().includes('hot') ||
        tag.toLowerCase().includes('most sold') ||
        tag.toLowerCase().includes('most read') ||
        tag.toLowerCase().includes('most tipped') ||
        tag.toLowerCase().includes('top lists')
    );
    const isRankingsMode = (platform && tag && platformSupportsRankingsTable && isRankingCategoryTag);
    
    let fromClause = 'books b';
    // 基础字段选择
    let selectFields = `b.id, b.platform, b.title, b.author, b.cover_url, b.reads, b.chapters, b.word_count, b.rating, b.review_count, b.status, b.is_completed, b.updated_at, b.external_id, b.trend_rate, b.scraped_at, b.category`;
    
    if (isRankingsMode) {
        fromClause = 'books b JOIN book_rankings r ON b.id = r.book_id';
        selectFields = `b.id, b.platform, b.title, b.author, b.cover_url, b.reads, b.chapters, b.word_count, b.rating, b.review_count, b.status, b.is_completed, b.updated_at, b.external_id, b.trend_rate, b.scraped_at, r.category`;
        selectFields += `, COALESCE(r.rank_order, b.rank_order) as rank_order`;
        
        whereParts = whereParts.map(p => {
            let clean = p;
            // 只有处于 Rank 模式时，才将分类过滤切换到 book_rankings 视图
            // 且使用正则表达式避免产生 b.b. 等双重前缀
            clean = clean.replace(/\b(b\.)?category\b/g, 'r.category');
            
            // 针对潜在遗漏的前缀进行补位 (仅对未打标的 title/description)
            if (!/^[rb]\./.test(clean)) {
                clean = clean.replace(/\b(title)\b/g, 'b.title');
                clean = clean.replace(/\b(description)\b/g, 'b.description');
            }
            return clean;
        });
    } else {
        selectFields += `, b.rank_order`;
    }

    // --- 注入动态趋势计算 (核心修复) ---
    if (selectedInterval) {
        // 使用 LATERAL JOIN 寻找周期前的最接近快照
        // 使用别名隔离 (h_前缀) 彻底解决 column ambiguous 歧义困扰
        fromClause += ` LEFT JOIN LATERAL (
            SELECT reads as h_reads, review_count as h_review_count, rating as h_rating, scraped_at as h_scraped_at
            FROM book_snapshots 
            WHERE book_id = b.id AND scraped_at <= NOW() - INTERVAL '${selectedInterval}'
            ORDER BY scraped_at DESC LIMIT 1
        ) h ON true`;

        // 引入历史排名关联 (如果存在)
        fromClause += ` LEFT JOIN LATERAL (
            SELECT rank_order as h_rank_order
            FROM book_rankings
            WHERE book_id = b.id AND category = b.category AND ranking_date <= CURRENT_DATE - INTERVAL '${selectedInterval}'
            ORDER BY ranking_date DESC LIMIT 1
        ) hr ON true`;

        // 计算动态趋势率：(当前 - 历史) / 历史
        // Amazon 专用贝叶斯平滑公式的 SQL 适配版
        const currentValSql = `(CASE WHEN b.platform = 'amazon' 
            THEN (LOG10(COALESCE(b.review_count, 0) + 1) * ((COALESCE(b.review_count, 0)::float / (NULLIF(COALESCE(b.review_count, 0) + 100, 0))) * COALESCE(NULLIF(b.rating, 0), 4.2) + (100.0 / (NULLIF(COALESCE(b.review_count, 0) + 100, 0))) * 4.2))
            ELSE COALESCE(b.reads, 0) END)`;
            
        const historyValSql = `(CASE WHEN b.platform = 'amazon' 
            THEN (LOG10(COALESCE(h.h_review_count, 0) + 1) * ((COALESCE(h.h_review_count, 0)::float / (NULLIF(COALESCE(h.h_review_count, 0) + 100, 0))) * COALESCE(NULLIF(h.h_rating, 0), 4.2) + (100.0 / (NULLIF(COALESCE(h.h_review_count, 0) + 100, 0))) * 4.2))
            ELSE COALESCE(h.h_reads, 0) END)`;

        selectFields += `, 
            CASE 
                WHEN COALESCE(${historyValSql}, 0) > 0 
                THEN ((${currentValSql} - ${historyValSql}) / ${historyValSql} * 100)
                WHEN COALESCE(${historyValSql}, 0) = 0 AND ${currentValSql} > 0 THEN 0.01
                ELSE b.trend_rate 
            END as dynamic_trend_rate,
            (COALESCE(hr.h_rank_order, 0) - NULLIF(b.rank_order, 0)) as rank_diff,
            (COALESCE(b.reads, 0) - COALESCE(h.h_reads, 0)) as reads_diff,
            (COALESCE(b.review_count, 0) - COALESCE(h.h_review_count, 0)) as reviews_diff`;
            
        // 如果是趋势排序，则把排序字段替换为动态计算的字段
        if (isTrendsSort) {
            effectiveSortField = 'dynamic_trend_rate';
        }
    } else {
        selectFields += `, b.trend_rate as dynamic_trend_rate`;
    }

    const whereClause = whereParts.length > 0 ? `WHERE ${whereParts.join(' AND ')}` : '';

    // 并行获取总数和数据
    const countQuery = safeQuery(`SELECT COUNT(DISTINCT b.id) FROM ${fromClause} ${whereClause}`, queryValues);

    const dataValues = [...queryValues, limit, offset];
    const lIdx = dataValues.length - 1;
    const oIdx = dataValues.length;

    let finalDataQueryString = ``;
    if (isRankingsMode && platform && tag) {
        finalDataQueryString = `
            SELECT * FROM (
                SELECT DISTINCT ON (b.id) ${selectFields}
                FROM ${fromClause}
                ${whereClause}
                ORDER BY b.id, COALESCE(r.rank_order, b.rank_order) ASC
            ) t
            ORDER BY rank_order ${effectiveSortOrder} NULLS LAST
            LIMIT $${lIdx} OFFSET $${oIdx}
        `;
    } else {
        const orderByField = (effectiveSortField === 'dynamic_trend_rate')
            ? 'dynamic_trend_rate'
            : (effectiveSortField === 'external_id' 
                ? `CAST(NULLIF(b.external_id, '') AS NUMERIC)` 
                : `b.${effectiveSortField}`);
            
        finalDataQueryString = `
            SELECT ${selectFields}
            FROM ${fromClause}
            ${whereClause}
            ORDER BY ${orderByField} ${effectiveSortOrder} NULLS LAST
            LIMIT $${lIdx} OFFSET $${oIdx}
        `;
    }

    const dataQuery = safeQuery(finalDataQueryString, dataValues);

    const [countRes, dataRes] = await Promise.all([countQuery, dataQuery]);
    const total = parseInt(countRes.rows[0].count);
    const books = dataRes.rows.map(row => {
        const novel = formatNovel(row);
        // 特殊处理：将动态计算的趋势注入
        if (row.dynamic_trend_rate !== undefined) {
            novel.trendRate = parseFloat(row.dynamic_trend_rate);
        }
        // 注入差异数据
        novel.rankDiff = row.rank_diff || 0;
        novel.readsDiff = parseInt(row.reads_diff || 0);
        novel.reviewsDiff = parseInt(row.reviews_diff || 0);
        return novel;
    });

    // V2 Optimization: 只要进入趋势视图 (即 limit 较小时，暗示 TrendsBoard 在渲染)，或者明确要求趋势排序，就获取快照
    if (books.length > 0 && (isTrendsSort || limit <= 20)) {
        const bookIds = books.map(b => b.id);
        const snapshotsRes = await safeQuery(`
            SELECT book_id, reads, rating, review_count, scraped_at
            FROM book_snapshots
            WHERE book_id = ANY($1)
            AND scraped_at >= NOW() - INTERVAL '14 days'
            ORDER BY book_id, scraped_at ASC
        `, [bookIds]);

        const snapshotsMap = snapshotsRes.rows.reduce((acc, s) => {
            if (!acc[s.book_id]) acc[s.book_id] = [];
            acc[s.book_id].push({
                reads: s.reads,
                rating: s.rating,
                review_count: s.review_count,
                scrapedAt: s.scraped_at.toISOString()
            });
            return acc;
        }, {});

        books.forEach(b => {
            b.history = snapshotsMap[b.id] || [];
        });
    }

    return {
        books,
        total,
        limit,
        offset
    };
});

/**
 * 获取书籍详情
 * 使用 React.cache() 为相同 ID 的请求去重
 */
export const getBookDetail = cache(async (id) => {
    // Ensure id is treated as integer since the DB column 'id' is integer
    const numericId = parseInt(id, 10);
    if (isNaN(numericId)) return null;

    const [bookRes, snapshotsRes] = await Promise.all([
        safeQuery('SELECT * FROM books WHERE id = $1', [numericId]),
        safeQuery(`
            SELECT reads, rating, review_count, scraped_at 
            FROM book_snapshots 
            WHERE book_id = $1 
            AND scraped_at >= NOW() - INTERVAL '90 days'
            ORDER BY scraped_at ASC
        `, [numericId])
    ]);

    const rows = bookRes.rows;
    if (rows.length === 0) return null;

    const book = formatNovel(rows[0]);
    book.category = rows[0].category;
    book.url = rows[0].book_url;
    
    // 注入历史快照数据用于走势图
    book.history = snapshotsRes.rows.map(s => ({
        reads: s.reads,
        rating: s.rating,
        review_count: s.review_count,
        scrapedAt: s.scraped_at.toISOString()
    }));

    return book;
});

/**
 * 提取标题中的核心关键词
 */
function extractTitleKeywords(title) {
    if (!title) return [];
    // 移除特殊字符，转为小写，按空格拆分
    const words = title.toLowerCase()
        .replace(/[^\w\s]/g, ' ')
        .split(/\s+/)
        .filter(word => {
            // 过滤掉常用停止词和过短的单词
            const stopWords = ['the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'with', 'by', 'of', 'my', 'his', 'her', 'their', 'your'];
            return word.length > 2 && !stopWords.includes(word);
        });
    // 去重
    return [...new Set(words)];
}

/**
 * 获取相关推荐书籍 - 增强型分层逻辑
 * 1. 核心相关：标题关键词匹配 (跨平台)
 * 2. 题材相关：同分类或标签重合
 * 3. 质量优先：按阅读量和评分排序
 */
export async function getRelatedBooks(currentBook, limit = 9) {
    if (!currentBook) return [];

    try {
        const keywords = extractTitleKeywords(currentBook.title);
        const tags = currentBook.tags || [];
        
        let keywordConditions = [];
        let keywordValues = [];
        
        if (keywords.length > 0) {
            keywordConditions = keywords.map((_, i) => `title ILIKE $${i + 6}`);
            keywordValues = keywords.map(k => `%${k}%`);
        }

        const keywordSql = keywordConditions.length > 0 ? `(${keywordConditions.join(' OR ')})` : 'FALSE';

        const sql = `
            SELECT *,
                CASE 
                    WHEN ${keywordSql} THEN 1
                    WHEN category = $3 AND standard_tags && $4 THEN 2
                    WHEN category = $3 OR standard_tags && $4 THEN 3
                    ELSE 4
                END as priority
            FROM books
            WHERE id != $1
            AND (
                ${keywordSql}
                OR category = $3
                OR standard_tags && $4
                OR platform = $2
            )
            ORDER BY priority ASC, reads DESC, rating DESC NULLS LAST
            LIMIT $5
        `;

        const params = [
            currentBook.id, 
            currentBook.platform, 
            currentBook.category, 
            tags, 
            limit, 
            ...keywordValues
        ];

        const res = await safeQuery(sql, params);
        return res.rows.map(formatNovel);
    } catch (error) {
        console.error('Error in getRelatedBooks:', error);
        return [];
    }
}

/**
 * 获取作者的其他作品
 */
export async function getAuthorBooks(author, currentBookId, limit = 4) {
    if (!author) return [];

    const res = await safeQuery(`
        SELECT * FROM books 
        WHERE author = $1
        AND id != $2
        ORDER BY reads DESC
        LIMIT $3
    `, [author, currentBookId, limit]);

    const authorBooks = res.rows;

    return authorBooks.map(formatNovel);
}

/**
 * 获取统计信息
 * 使用 React.cache() 去重，使用 Promise.all 并行查询
 */
export const getStats = cache(async () => {
    // 优化：并行执行所有查询 (Vercel best practice: async-parallel)
    const [totalBooksRes, latestUpdateRes, platformCountsRes] = await Promise.all([
        safeQuery('SELECT COUNT(*) FROM books'),
        safeQuery('SELECT MAX(updated_at) FROM books'),
        safeQuery('SELECT platform, COUNT(*) as count FROM books GROUP BY platform')
    ]);

    const totalBooksResult = totalBooksRes.rows;
    const latestUpdateResult = latestUpdateRes.rows;
    const platformCounts = platformCountsRes.rows;

    const platformStats = {};
    platformCounts.forEach(row => {
        platformStats[row.platform] = parseInt(row.count);
    });

    return {
        totalBooks: parseInt(totalBooksResult[0].count),
        platformStats,
        latestUpdate: latestUpdateResult[0].max ? latestUpdateResult[0].max.toISOString() : null
    };
});

/**
 * 获取所有标签
 * 使用 React.cache() 去重
 */
export const getTags = cache(async () => {
    const res = await safeQuery(`
    SELECT unnest(standard_tags) as tag, COUNT(*) as count
    FROM books
    WHERE standard_tags IS NOT NULL AND array_length(standard_tags, 1) > 0
    GROUP BY tag
    ORDER BY count DESC
  `);

    return res.rows.map(row => ({
        name: row.tag,
        count: parseInt(row.count)
    }));
});

/**
 * 高效获取每个平台的前 N 本书 (用于静态生成的优化)
 * 使用 Window Function 只需一次数据库查询即可覆盖所有平台
 */
export async function getTopBooksPerPlatform(platforms, limitPerPlatform = 12) {
    try {
        const res = await safeQuery(`
      WITH RankedBooks AS (
        SELECT id, platform,
               ROW_NUMBER() OVER (PARTITION BY platform ORDER BY reads DESC) as rank
        FROM books
        WHERE platform = ANY($1)
      )
      SELECT id FROM RankedBooks WHERE rank <= $2
    `, [platforms, limitPerPlatform]);
        const rows = res.rows;
        return rows.map(r => r.id);
    } catch (error) {
        console.error('Error in getTopBooksPerPlatform:', error);
        return [];
    }
}
