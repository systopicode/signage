-- The latest events of one server and its players, newest first.
-- Columns one by one: only a statement that names a column gets it added
-- by the provisioner when the model gains one (`*` never fails).

SELECT
    signage_event_id,
    signage_event_server_id,
    signage_event_player_id,
    signage_event_type,
    signage_event_message,
    signage_event_created,
    signage_event_created_by_id
FROM signage_events
WHERE signage_event_server_id = :server
  AND (:allTypes = 1 OR signage_event_type = :eventType)
  AND (:allDevices = 1 OR signage_event_player_id = :player OR (:serverOnly = 1 AND signage_event_player_id IS NULL))
ORDER BY signage_event_created DESC, signage_event_id DESC
LIMIT 30
