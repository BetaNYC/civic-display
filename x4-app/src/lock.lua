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
-- hourly and draw a note asking for the power key. One or two such wakes have other causes (a wake that came
-- early, battery under 20%), so they keep the schedule. The host resets the interval when the lock screen
-- starts again, so nothing here outlives the power key.
local NONET_MAX, NONET_WAIT = 3, 3600
local nonet, nonet_since = 0, nil   -- wakes in a row with no network (this one included), and since when
local function hhmm()
  local ok, t = pcall(function() return ctx.clock:now() end)
  if not ok or type(t) ~= 'table' or not tonumber(t.hour) then return '?' end
  return string.format('%02d:%02d', t.hour, tonumber(t.minute) or 0)
end
local function note_nonet()
  local net = ctx.lock ~= nil and ctx.lock.net == true
  if net then nonet = 0 else nonet = (tonumber(read('nonet.txt') or '') or 0) + 1 end
  nonet_since = nil
  if nonet == 1 then nonet_since = hhmm(); pcall(function() ctx.storage:write('nonet_at.txt', nonet_since) end)
  elseif nonet > 1 then nonet_since = read('nonet_at.txt') or '?' end
  pcall(function() ctx.storage:write('nonet.txt', tostring(nonet)) end)
end
function on_load()
  local nw = next_wake()
  tele.reason = ctx.lock and tostring(ctx.lock.reason) or 'lock'
  tele.next_s = nw
  note_nonet()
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
-- KD-26: a white box at the bottom, over the last picture, so someone in the room knows what to do
local function draw_nonet(gg)
  if nonet < NONET_MAX then return end
  local f = ctx.fonts and ctx.fonts.small
  gg:rect(8, H - 84, W - 16, 76, { fill = true, color = 0 })
  gg:rect(8, H - 84, W - 16, 76, { color = 15, line_width = 2 })
  gg:text(20, H - 74, 'No Wi-Fi since ' .. tostring(nonet_since or '?') .. '.', { font = f })
  gg:text(20, H - 44, 'Press the power button to fix it.', { font = f })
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
