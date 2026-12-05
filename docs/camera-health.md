# Camera health card (icepro fork)

`custom:ss-health-card` shows how often each camera lost its connection to
Surveillance Station, read from SS's own log, so the history survives Home
Assistant restarts and nothing is recorded on HA.

- Per camera: number of disconnects, total and longest downtime, last drop,
  whether it is down now, and a strip marking the outages across the window.
  Tap a camera to list its outages.
- Windows: 3 h, 12 h, today, 24 h, 7 days, 30 days (the command accepts up
  to 31 days).
- An outage starts at SS's "is disconnected and trying to reconnect" or
  "connection was lost" line and ends at "connection was restored". One still
  open counts up to now. Outages that cross the window's edge are clipped to it.
  The log is read back 6 hours before the window to know who was already down.
- - SS keeps a limited log; when it ends inside the window the card says how far
  back it goes.
- The card only lists cameras that dropped; the eye button shows them all.

Card options: `title`, `range` (`3h|12h|today|24h|7d|30d`, default `today`),
`show_all` (default false), `refresh` (seconds, default 60, 0 = never).

The card calls the WebSocket command `surveillance_station/camera_health`
(`start`, optional `end`, `entry_id`). It is **admin only**, since it reads the
NAS log; a non-admin sees "Only administrators can see the camera log."
The DSM user needs read access to SS's log (the All-Object Spectator profile
has it).
