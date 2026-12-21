WITH RECURSIVE tree AS (
    SELECT e.id, e.entity_type, e.external_code, e.name, e.status,
           0 AS depth, e.external_code AS path
    FROM entities e
    WHERE e.entity_type = 'project'
    UNION ALL
    SELECT child.id, child.entity_type, child.external_code, child.name, child.status,
           t.depth + 1, t.path || ' > ' || child.external_code
    FROM tree t
    JOIN entity_links l ON l.parent_id = t.id
    JOIN entities child ON child.id = l.child_id
)
SELECT depth, REPEAT('  ', depth) || entity_type AS level,
       external_code, name, status, path
FROM tree
ORDER BY path;
