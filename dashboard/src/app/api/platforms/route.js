import { NextResponse } from 'next/server';
import { getPlatforms } from '@/lib/data';

export async function GET() {
    try {
        const data = await getPlatforms();
        return NextResponse.json({
            success: true,
            data
        });
    } catch (error) {
        console.error('API Error /api/platforms:', error);
        return NextResponse.json({
            success: false,
            error: error.message
        }, { status: 500 });
    }
}
