-- Lock screen: ask for a new picture, draw when it lands, then tell the host we are done.
-- Built-in wake schedule (since 0.4.3; same every day). From 0.5.0 Home Assistant may send a different
-- next wake in its webhook reply; this table is the fallback when it doesn't.
--   00:00-05:00 every 60 min
--   05:00-05:30 every 10 min
--   05:30-09:00 every 3 min
--   09:00-24:00 every 10 min
-- A wake never jumps past the next switch time, so each part starts on time (a wake at 5:22 aims at 5:30).
-- The host allows 30-3600 s.
local SCHEDULE = {   -- { starts at (minutes after midnight), every (seconds) }
  { 0, 3600 }, { 300, 600 }, { 330, 180 }, { 540, 600 },
}
local function next_wake()
  local ok, t = pcall(function() return ctx.clock:now() end)
  if not ok or type(t) ~= "table" or not tonumber(t.hour) then return 600 end
  local now = t.hour * 3600 + (tonumber(t.minute) or 0) * 60 + (tonumber(t.second) or 0)
  local every, nxt = 600, 86400
  for i, s in ipairs(SCHEDULE) do
    if now >= s[1] * 60 then
      every = s[2]
      nxt = SCHEDULE[i + 1] and SCHEDULE[i + 1][1] * 60 or 86400
    end
  end
  return math.max(30, math.min(every, nxt - now))
end
local busy = false
-- 0.5.0: once the report is in, use the next wake HA sent back, if any. It is set late, after the built-in
-- one, so if the host ignores a late call nothing is lost. Its own step, outside the network callback (KD-19).
local function finish()
  if ha_next_s and ha_next_s ~= tele.next_s then
    local ok, r = pcall(function() return ctx.lock:set_interval(ha_next_s) end)
    wlog(string.format('ha next=%ds set=%s', ha_next_s, ok and tostring(r) or 'error'))
  end
  busy = false; redraw()
end
-- 0.6.1: Wi-Fi lockout (KD-26). Once Wi-Fi has failed 3 times in a row while locked, the host gives every
-- later lock-screen session no network (lock.net=false) until someone presses the power key (XTApp docs,
-- section 15, "ctx.lock.net"). Seen 2026-12-21/22: no network from about 22:30 to 06:26, every wake on time.
-- Waking every 3-10 minutes then only uses battery. So after NONET_MAX wakes in a row with no network, wake
-- hourly and draw a note asking for the power key (or for a charger, when the battery is under 20%: the host
-- withholds the network for that too). One or two such wakes can be a wake that came early, so they keep the
-- schedule. A 'first' session (the power key) starts the count over. The host resets the interval when the lock screen
-- starts again, so nothing here outlives the power key.
local NONET_MAX, NONET_WAIT = 3, 3600
local nonet, nonet_since = 0, nil   -- wakes in a row with no network (this one included), and since when
local low_batt = false              -- under 20% and not charging: the host withholds the network for that too
local function hhmm()
  local ok, t = pcall(function() return ctx.clock:now() end)
  if not ok or type(t) ~= 'table' or not tonumber(t.hour) then return '?' end
  return string.format('%02d:%02d', t.hour, tonumber(t.minute) or 0)
end
local function note_nonet()
  local net = ctx.lock ~= nil and ctx.lock.net == true
  -- a 'first' session starts a new lock period: the host's own failure count starts over, so ours does too
  local prev = tonumber(read('nonet.txt') or '') or 0
  if ctx.lock and ctx.lock.reason == 'first' then prev = 0 end
  if net then nonet = 0 else nonet = prev + 1 end
  nonet_since = nil
  if nonet == 1 then nonet_since = hhmm(); pcall(function() ctx.storage:write('nonet_at.txt', nonet_since) end)
  elseif nonet > 1 then nonet_since = read('nonet_at.txt') or '?' end
  pcall(function() ctx.storage:write('nonet.txt', tostring(nonet)) end)
  low_batt = false
  if not net then
    pcall(function()
      local b = ctx.device:battery()
      low_batt = type(b) == 'table' and tonumber(b.percent) ~= nil and tonumber(b.percent) < 20 and not b.charging
    end)
  end
end
-- The note must read the same way up as the picture. Civic Display turns its landscape picture clockwise by
-- default (renderer.py, rotate "cw"), so the note is drawn landscape in a layer and turned 90 degrees, along
-- the picture's bottom edge (the screen's left edge). The layer is made here: a layer can't be drawn into
-- from on_draw. Without the host's image_transform capability the note is drawn upright instead.
local NOTE_ROT = 90
local NOTE_W, NOTE_H = 760, 76
local note_layer = nil
local function note_lines()
  if low_batt then return 'No Wi-Fi: the battery is low.', 'Plug in the X4 to charge it.' end
  return 'No Wi-Fi since ' .. tostring(nonet_since or '?') .. '.', 'Press the power button to fix it.'
end
local function box(g, w, h)
  local f = ctx.fonts and ctx.fonts.small
  local l1, l2 = note_lines()
  g:rect(0, 0, w, h, { fill = true, color = 0 })
  g:rect(0, 0, w, h, { color = 15, line_width = 2 })
  g:text(12, 10, l1, { font = f })
  g:text(12, 40, l2, { font = f })
end
local function make_note()
  if nonet < NONET_MAX then return end
  if not (ctx.capabilities and ctx.capabilities.image_transform) then return end
  pcall(function()
    local l = ctx.layers:create(NOTE_W, NOTE_H)
    if not l then return end
    l:draw(function(g) box(g, NOTE_W, NOTE_H) end)
    note_layer = l
  end)
end
function on_load()
  local nw = next_wake()
  tele.reason = ctx.lock and tostring(ctx.lock.reason) or 'lock'
  tele.next_s = nw
  note_nonet()
  make_note()
  local ask = nw
  if nonet >= NONET_MAX then ask = NONET_WAIT end
  local oks, sa = pcall(function() return ctx.lock:set_interval(ask) end)
  wlog(string.format('lock wake reason=%s lock.net=%s net=%s next=%ds set=%s nonet=%d',
    ctx.lock and tostring(ctx.lock.reason) or '?', ctx.lock and tostring(ctx.lock.net) or '?',
    tostring(ctx.net ~= nil), ask, oks and tostring(sa) or 'error', nonet))
  busy = refresh_all(function()   -- the redraw in finish() ends the session
    if not pcall(function() ctx:after(50, finish) end) then finish() end
  end)
end
local function draw_nonet(gg)
  if nonet < NONET_MAX then return end
  if note_layer then
    -- turned about its top-left corner: x 8..84, y 20..780
    -- drawing calls return nothing on success and nil, err on failure (docs section 6)
    local _, err = gg:image(note_layer, 8 + NOTE_H, (H - NOTE_W) // 2, { rotate = NOTE_ROT, pivot_x = 0, pivot_y = 0 })
    if err == nil then return end
  end
  -- fallback: upright, at the bottom of the screen
  pcall(function()
    gg:rect(8, H - 84, W - 16, 76, { fill = true, color = 0 })
    local l1, l2 = note_lines()
    local f = ctx.fonts and ctx.fonts.small
    gg:rect(8, H - 84, W - 16, 76, { color = 15, line_width = 2 })
    gg:text(20, H - 74, l1, { font = f })
    gg:text(20, H - 44, l2, { font = f })
  end)
end
function on_draw(c, gg)
  if not gg then return end
  local ok, err = pcall(draw, gg)
  if not ok then pcall(function() gg:text(10, 760, 'lock error: ' .. tostring(err):sub(1, 40)) end) end
  pcall(draw_nonet, gg)
  if not busy then pcall(function() ctx.lock:done() end) end
end
function on_tick() if busy then extend() end end   -- keep asking for time while the download waits
function on_input() return false end
