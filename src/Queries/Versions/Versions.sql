-- Every version, by server, newest first. The columns are named one by one:
-- only a statement that names a column the model got later makes the
-- provisioner add it (and run its migration, src/Migrations/).

SELECT
    signage_version_id,
    signage_version_server_id,
    signage_version_number,
    signage_version_manifest_hash,
    signage_version_files,
    signage_version_size,
    signage_version_created,
    signage_version_created_by_id,
    signage_version_released,
    signage_version_released_by_id
FROM signage_versions
ORDER BY signage_version_server_id, signage_version_number DESC
