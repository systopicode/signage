-- Every page that is not in the trash: id, parent, place among its siblings, label.

SELECT
    node_id AS node,
    node_parent_node_id AS parent,
    node_ordering AS ordering,
    page_label AS label,
    page_modified_date AS modified
FROM cms_nodes
LEFT JOIN cms_pages ON page_node_id = node_id AND (page_language_iso = :lang OR page_language_iso = '*')
WHERE node_type = 'page' AND node_is_trashed = 0

-- :lang
