import { NextResponse } from 'next/server';
import { getBooks } from '@/lib/data';

export async function GET(request) {
    const { searchParams } = new URL(request.url);

    const params = {
        platform: searchParams.get('platform'),
        tag: searchParams.get('tag'),
        type: searchParams.get('type'),
        time: searchParams.get('time'),
        dimension: searchParams.get('dimension'),
        status: searchParams.get('status'),
        updatedWithin: searchParams.get('updatedWithin'), // 新增
        sort: searchParams.get('sort') || 'reads',
        order: searchParams.get('order'), // 新增
        limit: parseInt(searchParams.get('limit') || '24'),
        offset: parseInt(searchParams.get('offset') || '0'),
    };

    try {
        const data = await getBooks(params);
        return NextResponse.json({
            success: true,
            data
        });
    } catch (error) {
        console.error('API Error /api/books:', error);

        // 处理非标准错误对象
        const errorMessage = error instanceof Error ? error.message : (error?.message || String(error));

        return NextResponse.json({
            success: false,
            error: errorMessage
        }, { status: 500 });
    }
}
