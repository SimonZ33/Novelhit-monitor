
-- 统一 Moboreader 分类命名
UPDATE books SET category = 'Genres-' || category 
WHERE platform = 'moboreader' 
AND category NOT LIKE 'Genres-%' 
AND category NOT LIKE 'Rankings-%';

-- 统一 Dreame 可能存在的旧命名 (如果有的话，基于 audit 发现它已经有 Genres- 和 Rankings-，但可能有漏网之鱼)
UPDATE books SET category = 'Genres-' || category 
WHERE platform = 'dreame' 
AND category NOT LIKE 'Genres-%' 
AND category NOT LIKE 'Rankings-%';

-- 验证更新结果
SELECT platform, category, COUNT(*) 
FROM books 
WHERE platform IN ('moboreader', 'dreame')
GROUP BY platform, category;
