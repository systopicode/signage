-- Every hub with its servers and their players, in the order of the tree.

SELECT
    signage_hubs.*,
    signage_servers.*,
    signage_players.*
FROM signage_hubs
LEFT JOIN signage_servers ON signage_server_hub_id = signage_hub_id
LEFT JOIN signage_players ON signage_player_server_id = signage_server_id
ORDER BY signage_hub_name, signage_hub_id, signage_server_name, signage_server_id, signage_player_name, signage_player_id
