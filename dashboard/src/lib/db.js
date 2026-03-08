import { neon, Pool } from '@neondatabase/serverless';

if (!process.env.DATABASE_URL) {
    throw new Error('DATABASE_URL is not defined in environment variables');
}

// export const sql = neon(process.env.DATABASE_URL); // Legacy: use pool instead for better stability in dev
export const pool = new Pool({ connectionString: process.env.DATABASE_URL });
