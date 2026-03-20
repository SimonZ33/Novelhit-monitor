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
        external_id: row.external_id || null, // 新增：保存原始排名序号
        url: row.book_url || '',
        globalScore: row.global_score ? parseFloat(row.global_score).toFixed(1) : null,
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
        limit = 50,
        offset = 0
    } = params;

    // 手动构建查询条件以适配 Pool
    let whereParts = [];
    let queryValues = [];

    if (platform) {
        queryValues.push(platform);
        whereParts.push(`platform = $${queryValues.length}`);
    }

    // 更新：状态筛选仅在选择特定平台时生效
    if (platform && status && status !== 'all') {
        if (status === 'completed') {
            whereParts.push(`(is_completed = true OR status = 'Completed')`);
        } else if (status === 'ongoing') {
            whereParts.push(`((is_completed = false AND status != 'Completed') OR status = 'Ongoing')`);
        }
    }

    // 新增：时间跨度过滤逻辑 (PostgreSQL 语法)
    if (updatedWithin && updatedWithin !== 'all') {
        if (updatedWithin === '24h') {
            whereParts.push(`updated_at >= NOW() - INTERVAL '24 hours'`);
        } else if (updatedWithin === '48h') {
            whereParts.push(`updated_at >= NOW() - INTERVAL '48 hours'`);
        } else if (updatedWithin === '3d') {
            whereParts.push(`updated_at >= NOW() - INTERVAL '3 days'`);
        } else if (updatedWithin === '7d') {
            whereParts.push(`updated_at >= NOW() - INTERVAL '7 days'`);
        }
    }

    // --- Amazon Specific Filter ---
    if (platform === 'amazon') {
        whereParts.push(`review_count >= 100`);
    }

    if (tag || (platform === 'amazon' && dimension === '0')) {
        let tagPattern = tag ? `%${tag}%` : null;

        if (platform === 'amazon' && dimension === '0') {
            if (tag) {
                // Simplified matching for Amazon: Type + Genre combinations
                queryValues.push(tagPattern);
                whereParts.push(`category ILIKE $${queryValues.length}`);
            } else {
                // Total ALL for Amazon: Match anything with Popular or New
                whereParts.push(`(category ILIKE '%Popular%' OR category ILIKE '%New%')`);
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
                const isBigCategoryOnly = ['Novels', 'Short Stories', 'Rankings', 'Ranking', 'Hot', 'New', 'Genres', 'Categories', 'Top 10 in the US', 'Top 10'].includes(tag);
                
                if (isBigCategoryOnly && !hasSeparator) {
                    if (platform === 'moboreader' && tag === 'Genres') {
                        whereParts.push(`(category NOT ILIKE '%-%')`);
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
                    queryValues.push(tag);
                    const tagIdx = queryValues.length;
                    whereParts.push(`(category = $${tagIdx} OR category ILIKE $${tagIdx} OR EXISTS (SELECT 1 FROM unnest(standard_tags) t WHERE t ILIKE $${tagIdx}))`);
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
            const conditions = parts.map((_, i) => `category ILIKE $${queryValues.length + i + 1}`);
            whereParts.push(`(${conditions.join(' AND ')})`);
            parts.forEach(p => queryValues.push(`%${p}%`));
        } else if (type) {
            whereParts.push(`category ILIKE $${queryValues.length + 1}`);
            queryValues.push(`%${type}%`);
        }
    } else if (['goodnovel', 'dreame', 'moboreader', 'wattpad'].includes(platform)) {
        // Rankings logic: Use rank_order (physical position) for sorting
        const tagLower = (tag || '').toLowerCase();
        const typeLower = (type || '').toLowerCase();
        
        const isRankings = tagLower.includes('ranking') || 
                          typeLower.includes('ranking') ||
                          tagLower.includes('most read') || 
                          tagLower.includes('most sold') || 
                          tagLower.includes('most tipped') ||
                          tagLower.includes('top 10') ||
                          tagLower.includes('hottest');

        if (isRankings) {
            defaultSortField = 'rank_order';
            defaultSortOrder = 'ASC';
        } else {
            defaultSortField = 'reads';
            defaultSortOrder = 'DESC';
        }
    } else if (['epub', 'galatea', 'joyread'].includes(platform)) {
        // Force Reads DESC for these platforms
        defaultSortField = 'reads';
        defaultSortOrder = 'DESC';
    }



    let effectiveSortField = defaultSortField;
    let effectiveSortOrder = defaultSortOrder;

    if (sort === 'reads') {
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

    // --- Global Aggregation Mode ---
    if (platform === 'global') {
        const globalDataQuery = `
            WITH normalized_books AS (
                SELECT 
                    id, platform, title, author, cover_url, reads, rating, review_count, trend_rate, rank_order,
                    LOWER(TRIM(REGEXP_REPLACE(title, '[^a-zA-Z0-9]', '', 'g'))) as norm_title,
                    LOWER(TRIM(REGEXP_REPLACE(author, '[^a-zA-Z0-9]', '', 'g'))) as norm_author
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
                    -- Global Score: (Rank Efficiency) + (Max Trend * 100) + (Multi-platform Bonus)
                    (100 - COALESCE(MIN(NULLIF(rank_order, 0)), 100)) + 
                    (MAX(trend_rate) * 100) + 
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
            SELECT COUNT(*) FROM (
                SELECT 1 FROM books GROUP BY LOWER(TRIM(REGEXP_REPLACE(title, '[^a-zA-Z0-9]', '', 'g'))), LOWER(TRIM(REGEXP_REPLACE(author, '[^a-zA-Z0-9]', '', 'g')))
            ) t
        `, []);

        const books = globalRes.rows.map(formatNovel);

        return {
            books,
            total: parseInt(globalCountRes.rows[0].count),
            limit,
            offset
        };
    }

    const whereClause = whereParts.length > 0 ? `WHERE ${whereParts.join(' AND ')}` : '';

    // 并行获取总数和数据
    const countQuery = safeQuery(`SELECT COUNT(*) FROM books ${whereClause}`, queryValues);

    // 数据查询需要额外的排序和分页参数
    const dataValues = [...queryValues, limit, offset];
    const lIdx = dataValues.length - 1;
    const oIdx = dataValues.length;

    // For external_id sorting, we cast to numeric to ensure proper rank ordering (1, 2, 11 instead of 1, 11, 2)
    const orderByField = effectiveSortField === 'external_id' 
        ? `CAST(NULLIF(external_id, '') AS NUMERIC)`
        : effectiveSortField;

    // IMPORTANT: PostgreSQL doesn't support $ placeholders for column names or ASC/DESC keywords.
    // We safely inject them here because effectiveSortField and effectiveSortOrder are controlled by our allow-list above.
    const dataQuery = safeQuery(`
        SELECT id, platform, title, author, cover_url, reads, chapters, rating, review_count, status, is_completed, updated_at, rank_order, external_id, trend_rate, scraped_at, category
        FROM books 
        ${whereClause}
        ORDER BY ${orderByField} ${effectiveSortOrder} NULLS LAST
        LIMIT $${lIdx} OFFSET $${oIdx}
    `, dataValues);

    const [countRes, dataRes] = await Promise.all([countQuery, dataQuery]);
    const total = parseInt(countRes.rows[0].count);
    const books = dataRes.rows.map(formatNovel);

    // V2 Optimization: For trend view, fetch the last 10 snapshots per book to render real sparklines
    if (books.length > 0 && sort.startsWith('trends_')) {
        const bookIds = books.map(b => b.id);
        const snapshotsRes = await safeQuery(`
            SELECT book_id, reads, rating, review_count, scraped_at
            FROM book_snapshots
            WHERE book_id = ANY($1)
            ORDER BY book_id, scraped_at ASC
        `, [bookIds]);

        // Group snapshots by book_id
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

        // Attach snapshots to book objects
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
        
        // 1. 获取第一层：标题关键词匹配 (Top 3)
        let layer1Books = [];
        if (keywords.length > 0) {
            const keywordConditions = keywords.map((_, i) => `title ILIKE $${i + 2}`);
            const layer1Query = `
                SELECT * FROM books 
                WHERE id != $1 
                AND (${keywordConditions.join(' OR ')})
                ORDER BY reads DESC, rating DESC NULLS LAST
                LIMIT 3
            `;
            const layer1Res = await safeQuery(layer1Query, [currentBook.id, ...keywords.map(k => `%${k}%`)]);
            layer1Books = layer1Res.rows;
        }

        // 2. 获取第二层：同题材/标签匹配 (补齐剩余名额)
        const layer1Ids = layer1Books.map(b => b.id);
        const remainingLimit = limit - layer1Books.length;
        
        let layer2Books = [];
        if (remainingLimit > 0) {
            let whereParts = ['id != $1'];
            let queryValues = [currentBook.id];
            
            // 排除第一层已经出现的书籍
            if (layer1Ids.length > 0) {
                whereParts.push(`id != ALL($2)`);
                queryValues.push(layer1Ids);
            }

            const currentIdx = queryValues.length;
            let genreConditions = [];
            
            if (currentBook.category) {
                queryValues.push(currentBook.category);
                genreConditions.push(`category = $${queryValues.length}`);
            }
            if (currentBook.tags && currentBook.tags.length > 0) {
                queryValues.push(currentBook.tags);
                genreConditions.push(`standard_tags && $${queryValues.length}`);
            }

            if (genreConditions.length > 0) {
                whereParts.push(`(${genreConditions.join(' OR ')})`);
                
                const layer2Query = `
                    SELECT * FROM books 
                    WHERE ${whereParts.join(' AND ')}
                    ORDER BY reads DESC, rating DESC NULLS LAST
                    LIMIT $${currentIdx + (genreConditions.length > 0 ? genreConditions.length : 0) + 1}
                `;
                
                // Fix query values indexing for limit
                const finalValues = [...queryValues, remainingLimit];
                const limitIdx = finalValues.length;
                
                const finalQuery = `
                    SELECT * FROM books 
                    WHERE ${whereParts.join(' AND ')}
                    ORDER BY reads DESC, rating DESC NULLS LAST
                    LIMIT $${limitIdx}
                `;
                
                const layer2Res = await safeQuery(finalQuery, finalValues);
                layer2Books = layer2Res.rows;
            }
        }

        // 3. 合并结果并格式化
        const allBooks = [...layer1Books, ...layer2Books];
        
        // 如果依然达不到 limit / 2，则用平台热门兜底
        if (allBooks.length < 3) {
            const fallbackRes = await safeQuery(`
                SELECT * FROM books 
                WHERE platform = $1 AND id != $2
                ORDER BY reads DESC
                LIMIT $3
            `, [currentBook.platform, currentBook.id, limit]);
            return fallbackRes.rows.map(formatNovel);
        }

        return allBooks.map(formatNovel);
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
