import { neon, Pool } from '@neondatabase/serverless';

if (!process.env.DATABASE_URL) {
    throw new Error('DATABASE_URL is not defined in environment variables');
}

// 修复 HMR 导致的连接池溢出 (Next.js 最佳实践)
let pool;
const poolConfig = {
    connectionString: process.env.DATABASE_URL,
    max: 10,
    idleTimeoutMillis: 30000,
    connectionTimeoutMillis: 5000,
};

if (process.env.NODE_ENV === 'production') {
    pool = new Pool(poolConfig);
} else {
    if (!global.pool) {
        global.pool = new Pool(poolConfig);
        console.log('✅ [DB] New connection pool created for development');
    }
    pool = global.pool;
}

export { pool };
