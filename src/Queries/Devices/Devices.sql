-- Every hub with its servers and their players, in the order of the tree.
-- The columns of signage_servers and signage_players are named one by one:
-- a column added to the model later is missing in an existing table, and
-- only a statement that names it gets it added by the provisioner (`*`
-- never fails).

SELECT
    signage_hubs.*,
    signage_server_id,
    signage_server_name,
    signage_server_hub_id,
    signage_server_auto_activate,
    signage_server_key,
    signage_server_vpn_address,
    signage_server_notes,
    signage_server_deliver_version_id,
    signage_server_activate_version_id,
    signage_server_active_version_id,
    signage_server_staged_version_id,
    signage_server_report,
    signage_server_last_seen,
    signage_player_id,
    signage_player_name,
    signage_player_server_id,
    signage_player_node_id,
    signage_player_reach,
    signage_player_key,
    signage_player_width,
    signage_player_height,
    signage_player_orientation,
    signage_player_input,
    signage_player_notes,
    signage_player_report,
    signage_player_last_seen
FROM signage_hubs
LEFT JOIN signage_servers ON signage_server_hub_id = signage_hub_id
LEFT JOIN signage_players ON signage_player_server_id = signage_server_id
ORDER BY signage_hub_name, signage_hub_id, signage_server_name, signage_server_id, signage_player_name, signage_player_id
