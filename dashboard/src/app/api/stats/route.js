import { NextResponse } from 'next/server';
import { getStats } from '@/lib/data';

export async function GET() {
    try {
        const data = await getStats();
        return NextResponse.json({
            success: true,
            data
        });
    } catch (error) {
        console.error('API Error /api/stats:', error);
        return NextResponse.json({
            success: false,
            error: error.message
        }, { status: 500 });
    }
}
