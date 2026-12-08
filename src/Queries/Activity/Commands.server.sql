-- The commands of one server: those not confirmed yet first, then the latest.
-- Columns one by one: only a statement that names a column gets it added
-- by the provisioner when the model gains one (`*` never fails).

SELECT
    signage_command_id,
    signage_command_server_id,
    signage_command_player_id,
    signage_command_command,
    signage_command_created,
    signage_command_created_by_id,
    signage_command_sent,
    signage_command_done,
    signage_command_ok,
    signage_command_result
FROM signage_commands
WHERE signage_command_server_id = :server
ORDER BY signage_command_done IS NOT NULL, signage_command_id DESC
LIMIT 20
