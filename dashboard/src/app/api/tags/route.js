import { NextResponse } from 'next/server';
import { getTags } from '@/lib/data';

export async function GET() {
    try {
        const data = await getTags();
        return NextResponse.json({
            success: true,
            data
        });
    } catch (error) {
        console.error('API Error /api/tags:', error);
        return NextResponse.json({
            success: false,
            error: error.message
        }, { status: 500 });
    }
}
