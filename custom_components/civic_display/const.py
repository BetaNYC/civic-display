"""Constants for Civic Display. Pure Python: no Home Assistant imports, so tests run without HA."""

DOMAIN = "civic_display"
NAME = "Civic Display"

# Config entry data (set at setup, never shown in the UI except through the options flow's URL page)
CONF_NAME = "name"
CONF_TOKEN = "device_token"      # long random secret in the picture URL
CONF_WEBHOOK_ID = "webhook_id"   # telemetry webhook id (also a secret)

# Options (all editable in the options flow)
CONF_WIDTH = "width"
CONF_HEIGHT = "height"
CONF_ROTATE = "rotate"
CONF_FORMAT = "format"
CONF_GREYS = "greys"
CONF_CRISP = "crisp"
CONF_JPEG_QUALITY = "jpeg_quality"
CONF_REFRESH_MIN_S = "refresh_min_s"
CONF_RENDER_ON_CHANGE = "render_on_change"
CONF_DEBOUNCE_S = "debounce_s"
CONF_LOCAL_ONLY = "local_only"
CONF_SCHEDULE = "schedule"
CONF_OVERDUE_GRACE_S = "overdue_grace_s"
CONF_LAYOUT = "layout"
CONF_LAYOUT_PREV = "layout_prev"   # the layout before the editor's last save, for Undo

ROTATIONS = ("cw", "ccw", "none")
FORMATS = ("png", "jpeg")
GREY_CHOICES = ("4", "2", "full")   # strings: they are a select in the UI
MAX_SIDE = 1024                     # the X4 refuses pictures over 1024 px a side

# Wake schedule the X4 app had built in at 0.4.3: (starts at, minutes after midnight; every, seconds).
# Written as text in the options flow: "00:00 3600, 05:00 600, 05:30 180, 09:00 600".
DEFAULT_SCHEDULE = "00:00 3600, 05:00 600, 05:30 180, 09:00 600"

DEFAULTS = {
    CONF_WIDTH: 800,
    CONF_HEIGHT: 480,
    CONF_ROTATE: "cw",
    CONF_FORMAT: "png",
    CONF_GREYS: "4",
    CONF_CRISP: True,
    CONF_JPEG_QUALITY: 30,
    CONF_REFRESH_MIN_S: 120,
    CONF_RENDER_ON_CHANGE: True,
    CONF_DEBOUNCE_S: 5,
    CONF_LOCAL_ONLY: True,
    CONF_SCHEDULE: DEFAULT_SCHEDULE,
    CONF_OVERDUE_GRACE_S: 120,
}

EVENT_REPORT = "civic_display_report"
SIGNAL_REPORT = "civic_display_report_{}"    # .format(entry_id): new telemetry arrived
SIGNAL_PICTURE = "civic_display_picture_{}"  # .format(entry_id): a new picture was drawn

IMAGE_URL = "/api/civic_display/{device_token}/image.{ext}"
WEBHOOK_URL = "/api/webhook/{webhook_id}"
EXAMPLE_LAYOUT = "kitchen-nyc.layout.json"   # bundled in examples/ inside the integration
