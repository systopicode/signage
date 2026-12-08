-- Every package with its versions, newest first.

SELECT
    signage_packages.*,
    signage_versions.*
FROM signage_packages
LEFT JOIN signage_versions ON signage_version_package_id = signage_package_id
ORDER BY signage_package_name, signage_package_id, signage_version_number DESC
