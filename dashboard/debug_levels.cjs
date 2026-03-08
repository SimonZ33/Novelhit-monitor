const { Pool } = require('@neondatabase/serverless');

async function run() {
    const pool = new Pool({ connectionString: 'postgresql://neondb_owner:npg_gd0wc7URDMZL@ep-polished-wildflower-aifskqv9.c-4.us-east-1.aws.neon.tech/neondb?sslmode=require' });
    try {
        const platform = 'amazon';

        // Level 1: Amazon All
        const res1 = await pool.query("SELECT COUNT(*) FROM books WHERE platform = $1", [platform]);
        console.log(`Level 1 (Amazon All) count: ${res1.rows[0].count}`);

        // Level 2: Genre All (e.g. Billionaire Romance)
        const genre = 'Billionaire Romance';
        // Matches "Billionaire Romance", "Billionaire Romance Popular", "Billionaire Romance New"
        const regex2 = `(^|,\\s*)${genre}(\\s+(Popular|New))?(,|$)`;
        const res2 = await pool.query(`SELECT COUNT(*) FROM books WHERE platform = $1 AND category ~* $2`, [platform, regex2]);
        console.log(`Level 2 (Billionaire Romance All) count: ${res2.rows[0].count}`);

        // Level 3: Genre + Type (e.g. Billionaire Romance Popular)
        const fullTag = 'Billionaire Romance Popular';
        const regex3 = `(^|,\\s*)${fullTag}(,|$)`;
        const res3 = await pool.query(`SELECT COUNT(*) FROM books WHERE platform = $1 AND category ~* $2`, [platform, regex3]);
        console.log(`Level 3 (Billionaire Romance Popular) count: ${res3.rows[0].count}`);

        // Samples for Level 2 to verify no "Romantic Comedy" leak
        console.log('\nSamples for Level 2 (Romance All):');
        const samples2 = await pool.query(`SELECT title, category FROM books WHERE platform = $1 AND category ~* $2 LIMIT 5`, [platform, regex2]);
        samples2.rows.forEach(r => console.log(`- ${r.title} [${r.category}]`));

    } catch (err) {
        console.error(err);
    } finally {
        await pool.end();
    }
}

run();
