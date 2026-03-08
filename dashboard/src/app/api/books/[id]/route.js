import { NextResponse } from 'next/server';
import { getBookDetail, getRelatedBooks, getAuthorBooks } from '@/lib/data';

/**
 * 获取单本书籍详情 API
 * Vercel best practice: async-parallel - 使用 Promise.all() 并行获取数据
 */
export async function GET(request, { params }) {
    const { id } = await params;

    try {
        const data = await getBookDetail(id);
        if (!data) {
            return NextResponse.json({
                success: false,
                error: 'Book not found'
            }, { status: 404 });
        }

        // Vercel best practice: async-parallel
        // 并行获取相关书籍和作者其他作品，消除瀑布请求
        const [related, authorBooks] = await Promise.all([
            getRelatedBooks(data, 6),
            getAuthorBooks(data.author, data.id, 6)
        ]);

        data.related = related;
        data.authorBooks = authorBooks;

        return NextResponse.json({
            success: true,
            data
        });
    } catch (error) {
        console.error(`API Error /api/books/${id}:`, error);
        return NextResponse.json({
            success: false,
            error: error.message
        }, { status: 500 });
    }
}
