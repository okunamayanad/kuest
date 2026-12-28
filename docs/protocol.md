# Kuest v1

The launcher owns an ADB reverse mapping on TCP 19001. The host listens on
127.0.0.1. One connection carries control and video for all slots. This local USB path relies
on trusted ADB access; the optional LAN transport uses pinned TLS and a pairing
token as described below.

## Control

Each control record is one UTF-8 JSON object followed by LF. The first byte is
`{`. Quest sends `{"type":"hello","version":1}` and receives `welcome` with
the same version. The host sends `ping` and the client answers `pong`.
Either side can send `off` to end the session.

Slot messages include integer `slot` and `generation`. Slot 0 belongs to
Plasma. Slots 1–11 carry apps. Replacing a slot or the Plasma UUID increments
the generation. Ignore data for older generations.

| Direction | type | Additional fields and effect |
| --- | --- | --- |
| Host → Quest | slot_open | title. Create a task or bind the existing dock |
| Host → Quest | slot_close | Finish the matching app task without sending minimize |
| Quest → host | ready | Surface available. Start a fresh AVC stream |
| Quest → host | resize | width, height in root view pixels. Debounced on both ends |
| Quest → host | focus | Refresh last use |
| Quest → host | minimize | Minimize the corresponding KWin window |
| Quest → host | input | kind is move, down, up or scroll. x and y are normalized video coordinates. Optional button is a Linux button code. dx and dy are scroll deltas |

## Video

Each binary record starts with ASCII `KST1`, a big-endian unsigned 16-bit
header length, then a big-endian unsigned 32-bit payload length. The next bytes
are a UTF-8 JSON header followed by one Annex B H.264 access unit (up to 16 MiB).
Header fields are slot, generation, width, height and pts_us. Dimensions describe
the encoded frame and can differ from the Quest view. The client fits the video
without stretching it and maps pointer input within that view.

The separate legacy host option `--window UUID` serves a single length-prefixed
AVC stream for older clients on localhost port 9001. The current APK uses v1.

## Transparent dock

An optional `"dock_regions":true` in the client hello enables a stable video
stream for slot 0. The host captures only the virtual output dedicated to Plasma.
Opening or dismissing a popup changes the visible rectangles in the KST1 header
without changing the video size, decoder, task or input coordinate system.

`regions` contains up to 64 normalized `[left, top, right, bottom]` rectangles.
The first is the visible panel, followed by popup rectangles clipped to that
output. An empty array hides the entire frame. The client uses presentation
timestamps to associate masks with decoded frames and bottom-aligns the panel.
The AVC payload still includes the background of the isolated output. The mask
controls presentation only. Pointer coordinates remain relative to that output.

For older clients the host keeps the original panel and popup capture behavior.
If the header lacks regions, the client draws the whole legacy frame.

## Native focus

Clients advertise `"focus_sync":true` in hello. The host then sends
`focus` (slot, generation, monotonically increasing seq) when the active KWin
window changes to a ready native panel. Android requests the existing AppTask
be foregrounded, and sends its actual window focus event. The callback
includes ack=seq only when it corresponds to a recent host request; otherwise
the host activates the corresponding KWin window. No hover is treated as a
focus event. Slot 0 is never raised by this path. Native Horizon spatial
raise/focus must be tested, since Android does not guarantee it.

## Optional USB audio v1 and Wi-Fi audio v2

When the Quest hello includes `"audio_v1":true`, a USB session may include
`audio_port` and `audio_token` in its welcome. The token is 32 random bytes
represented as 64 hexadecimal characters, scoped to the control session. It
must not be sent or logged on an unauthenticated network. Old clients ignore
these fields and get video/control only.

The launcher maps TCP 19002 using ADB reverse. The USB audio server binds
127.0.0.1 only. An independent audio socket connects to that port through
USB only, so audio cannot block the control/video writer. It begins with:

1. Four ASCII bytes `KUA1`.
2. The raw 32-byte token (not its ASCII hex representation).
3. A one-byte microphone capability: 0 (not granted/unavailable), 1 (granted).

Only a matching token and valid capability can create the session-scoped
PipeWire endpoints. The host responds with `0x06` followed by a one-byte
actual microphone capability. If the source cannot be created, it returns
0 and the speaker remains available. A bad handshake is closed without
creating audio endpoints.

The remainder of the socket contains raw signed 16-bit little-endian PCM at
48 kHz, stereo host→Quest and mono Quest→host (only if enabled in the ack).
Both sides use 20 ms frames (3840 and 1920 bytes, respectively); TCP record
boundaries are not frame boundaries. A full microphone FIFO drops frames
rather than queuing unbounded audio when no PC client uses the source. Audio
failure is independent of video and can reconnect with the current token.
Audio devices and token disappear on session teardown. No default audio
device is changed.

Wi-Fi clients advertise `"audio_v2":true` on the authenticated pinned TLS
control session. The host offers a new random 32-byte audio token and a
separate port (19004 by default) on the paired LAN address only. Clients
connect using the same USB-provisioned certificate pin, including the TLS
handshake, then send the same KUA1 handshake inside TLS. A non-USB audio
listener cannot use plaintext. The TLS audio loop owns all OpenSSL I/O
on one thread; PCM backpressure is bounded independently of video.
USB clients keep the loopback v1 path. The desktop sink/source lease remains
through USB/Wi-Fi handover and is released when the logical session ends;
microphone permission changes may recreate the lease. Stale frames are
discarded on reconnect. No default device settings are changed.

# USB ↔ Wi-Fi handover

- Launcher binds the existing plaintext TCP 19001 only on loopback for ADB reverse.
  Physical USB is verified before it enables optional LAN TLS. It restores only
  its own reverse mapping when the same Quest is reconnected.
- TCP 19003 listens on one source address chosen from the routing table
  (`--lan-host auto`), or an explicitly supplied address (`--lan-host ADDRESS`).
  This path uses TLS 1.2+ with a host-specific certificate. There is no plaintext
  LAN fallback or discovery; an unavailable LAN listener leaves USB working.
- First USB hello receives a host certificate SHA-256 pin, random 256-bit token
  and endpoint. The host identity and token live in a private per-user state
  directory; the headset keeps them in app-private, non-backed-up storage.
  A LAN client checks the exact pin before sending its token; the host must
  authenticate the token before handing a connection to the desktop session.
  Untrusted LAN connections never start the desktop bridge or receive video.
- `transport_switch:true` opts into resumable sessions. A welcome message has
  `session` (random logical identity), `resumed`, `transport` (`usb` or `wifi`),
  and `slots`, a snapshot of current slot IDs, generations, titles and sizes.
  Only USB welcome includes `pairing`. Clients present the session identity
  and, for Wi-Fi, the paired token in hello. USB has priority over Wi-Fi.
- On a lost transport, the host stops video and releases input while retaining
  its leased virtual outputs for 12 seconds. The Quest retains existing native
  activities during this interval. On resume the authoritative slot manifest
  reconciles missed close/open events and fresh ready messages restart AVC
  streams; no old frames or writes cross connection epochs. A longer outage
  restores the desktop and discards old app activities.
- While on Wi-Fi, the headset probes the local reverse endpoint using a
  `{"type":"probe","version":1}` record. Only USB responds with
  `{"type":"probe_ack"}`; probes never enter the desktop session. When the
  reverse mapping becomes available, the headset reconnects using USB.
- The dock displays the current transport or reconnecting state.
- Audio v2 negotiates its own authenticated encrypted connection. Initial
  purely wireless setup and discovery are deferred. A future explicitly
  selected Tailscale IP can be an endpoint without coupling the protocol to
  Tailscale. Existing placement is retained during a brief handover; native
  Horizon pose restore across app/session restarts is a separate feature.
