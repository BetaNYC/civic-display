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
function on_load()
  local nw = next_wake()
  tele.reason = ctx.lock and tostring(ctx.lock.reason) or 'lock'
  tele.next_s = nw
  local oks, sa = pcall(function() return ctx.lock:set_interval(nw) end)
  wlog(string.format('lock wake reason=%s lock.net=%s net=%s next=%ds set=%s',
    ctx.lock and tostring(ctx.lock.reason) or '?', ctx.lock and tostring(ctx.lock.net) or '?',
    tostring(ctx.net ~= nil), nw, oks and tostring(sa) or 'error'))
  busy = refresh_all(function()   -- the redraw in finish() ends the session
    if not pcall(function() ctx:after(50, finish) end) then finish() end
  end)
end
function on_draw(c, gg)
  if not gg then return end
  local ok, err = pcall(draw, gg)
  if not ok then pcall(function() gg:text(10, 760, 'lock error: ' .. tostring(err):sub(1, 40)) end) end
  if not busy then pcall(function() ctx.lock:done() end) end
end
function on_tick() if busy then extend() end end   -- keep asking for time while the download waits
function on_input() return false end
