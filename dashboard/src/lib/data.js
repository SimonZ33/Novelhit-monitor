import { cache } from 'react';
import { pool } from './db';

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
        recommendations: row.recommendations || [],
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
            return row.created_at ? new Date(row.created_at).toISOString().split('T')[0] : '';
        })(),
        updatedAt: row.updated_at ? new Date(row.updated_at).toISOString() : null,
        platform: row.platform,
        category: row.category,
        rank_order: row.rank_order || 0,
        url: row.book_url || ''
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
        moboreader: { id: 'moboreader', name: 'Moboreader', shortName: 'MR', color: '#06b6d4' }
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
        dimension, // 0: category, 1: standard_tags
        status,
        sort = 'reads',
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

    if (status && status !== 'all') {
        if (status === 'completed') {
            whereParts.push(`is_completed = true`);
        } else if (status === 'ongoing') {
            whereParts.push(`is_completed = false`);
        }
    }

    if (tag || (platform === 'amazon' && dimension === '0')) {
        let tagPattern = tag ? `%${tag}%` : null;

        if (platform === 'amazon' && dimension === '0') {
            const amazonSuffixes = '(Popular|New)';
            if (tag) {
                // 如果只选了大分类 (Popular/New)，则匹配所有以此结尾的 category
                const isBigCategoryOnly = tag === 'Popular' || tag === 'New';
                if (isBigCategoryOnly) {
                    queryValues.push(`% ${tag}`);
                    whereParts.push(`category ILIKE $${queryValues.length}`);
                } else {
                    // 正则匹配: 必须包含 tag 对应的后缀，支持逗号分隔列表
                    queryValues.push(`(^|,\\s*)${tag} ${amazonSuffixes}(,|$)`);
                    whereParts.push(`category ~* $${queryValues.length}`);
                }
            } else {
                // Amazon 总 ALL 逻辑
                queryValues.push(` ${amazonSuffixes}(,|$)`);
                whereParts.push(`category ~* $${queryValues.length}`);
            }
        } else if (tag) {
            queryValues.push(tagPattern);
            const tagIdx = queryValues.length;

            if (dimension === '1') {
                whereParts.push(`EXISTS (SELECT 1 FROM unnest(standard_tags) t WHERE t ILIKE $${tagIdx})`);
            } else {
                // 对于 GoodNovel/Wattpad 等，如果只选了大分类，也支持模糊匹配
                const isBigCategoryOnly = ['Novels', 'Short Stories', 'Ranking', 'Hot', 'New'].includes(tag);
                if (isBigCategoryOnly) {
                    queryValues.push(`${tag}%`); // 'Ranking%' 等
                    whereParts.push(`category ILIKE $${queryValues.length}`);
                } else {
                    whereParts.push(`(category ILIKE $${tagIdx} OR EXISTS (SELECT 1 FROM unnest(standard_tags) t WHERE t ILIKE $${tagIdx}))`);
                }
            }
        }
    }

    // --- Wattpad Overrides ---
    let effectiveSort = sort;
    let effectiveLimit = limit;

    if (platform === 'wattpad') {
        if (tag === 'Top 10 in the US') {
            effectiveSort = 'rank_order';
            effectiveLimit = 10;
        } else if (tag && tag.includes(' Hot')) {
            effectiveSort = 'rank_order';
        } else if (tag && tag.includes(' New')) {
            effectiveSort = 'reads';
        } else if (!tag) {
            // ALL view defaults to reads
            effectiveSort = sort === 'rank_order' ? 'reads' : sort;
        }
    }

    if (platform === 'goodnovel') {
        if (tag && tag.includes('Ranking')) {
            effectiveSort = 'rank_order';
        } else if (!tag) {
            // ALL view defaults to reads
            effectiveSort = sort === 'rank_order' ? 'reads' : sort;
        }
    }

    const whereClause = whereParts.length > 0 ? `WHERE ${whereParts.join(' AND ')}` : '';

    // 并行获取总数和数据
    const countQuery = safeQuery(`SELECT COUNT(*) FROM books ${whereClause}`, queryValues);

    // 数据查询需要额外的排序和分页参数
    const dataValues = [...queryValues, effectiveSort, effectiveLimit, offset];
    const sIdx = dataValues.length - 2;
    const lIdx = dataValues.length - 1;
    const oIdx = dataValues.length;

    const dataQuery = safeQuery(`
        SELECT id, platform, title, author, cover_url, reads, chapters, rating, review_count, status, is_completed, updated_at, rank_order 
        FROM books 
        ${whereClause}
        ORDER BY 
            (CASE WHEN $${sIdx} = 'rank_order' THEN rank_order ELSE NULL END) ASC NULLS LAST,
            (CASE WHEN $${sIdx} = 'reads' THEN reads ELSE NULL END) DESC NULLS LAST,
            (CASE WHEN $${sIdx} = 'reviews' OR $${sIdx} = 'comments' THEN review_count ELSE NULL END) DESC NULLS LAST,
            (CASE WHEN $${sIdx} = 'rating' THEN rating ELSE NULL END) DESC NULLS LAST,
            (CASE WHEN $${sIdx} = 'chapters' THEN chapters ELSE NULL END) DESC NULLS LAST,
            (CASE WHEN $${sIdx} = 'date' THEN updated_at ELSE NULL END) DESC NULLS LAST,
            -- Fallback
            reads DESC NULLS LAST
        LIMIT $${lIdx} OFFSET $${oIdx}
    `, dataValues);

    const [countRes, dataRes] = await Promise.all([countQuery, dataQuery]);
    const total = parseInt(countRes.rows[0].count);

    return {
        books: dataRes.rows.map(formatNovel),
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
    const res = await safeQuery('SELECT * FROM books WHERE id = $1', [id]);
    const rows = res.rows;
    if (rows.length === 0) return null;

    const book = formatNovel(rows[0]);
    book.category = rows[0].category;
    book.url = rows[0].book_url;
    book.recommendations = rows[0].recommendations || [];
    return book;
});

/**
 * 获取相关推荐书籍
 */
export async function getRelatedBooks(currentBook, limit = 4) {
    if (!currentBook) return [];

    // 简单算法：同平台 & (同分类 OR 同标签) & 非本书 & 热门
    // 使用 sql 模板字符串防止注入
    const res = await safeQuery(`
        SELECT * FROM books 
        WHERE platform = $1
        AND id != $2
        ORDER BY reads DESC
        LIMIT $3
    `, [currentBook.platform, currentBook.id, limit]);

    const related = res.rows;

    return related.map(formatNovel);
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
