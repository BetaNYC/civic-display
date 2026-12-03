-- Shared by the app and the lock screen (bundle.py puts it in front of each; the host has no require).
-- The picture is 480x800 already (Civic Display in Home Assistant turns the landscape layout), so it is drawn as is.
local URL = '__X4_URL__'   -- set per display by build.py, from local.json
local W, H = 480, 800
-- KD-19: copying the 57 KB picture inside the network callback blew the host's time budget
-- ("App timed out and closed. net index.lua:94"). So the download goes to the slot not on screen,
-- and a tiny pointer file says which slot is current: nothing large is read or copied in the callback.
local SLOTS = { a = 'pic_a.jpg', b = 'pic_b.jpg' }
local HOOK = '__X4_HOOK__'   -- Civic Display telemetry webhook for this display, set by build.py ('' = off)
local ha_next_s = nil   -- 0.5.0: the next wake HA sent back in its webhook reply; nil = use the built-in schedule
local pending, shown = false, nil
local tele = { reason = 'app' }   -- diagnostic telemetry, sent with each battery report (2026-11-28)

local function read(name)
  local ok, s = pcall(function() return ctx.storage:read(name) end)
  return (ok and type(s) == 'string') and s or nil
end
local function cur_slot()
  local c = read('slot.txt')
  return (c == 'b') and 'b' or 'a'
end
local function other_slot() return cur_slot() == 'a' and 'b' or 'a' end
local function extend() pcall(function() ctx.budget:extend() end) end

local function redraw() pcall(function() ctx:invalidate() end) end

-- wakes.txt: the last 30 wakes and what they did, for reading off the card (Weather app's idea)
local function wlog(s)
  pcall(function()
    local t = ctx.clock:now()
    local lines = {}
    for l in (read('wakes.txt') or ''):gmatch('[^\n]+') do lines[#lines + 1] = l end
    lines[#lines + 1] = string.format('%02d:%02d:%02d %s', t.hour or 0, t.minute or 0, t.second or 0, s)
    while #lines > 30 do table.remove(lines, 1) end
    ctx.storage:write('wakes.txt', table.concat(lines, '\n') .. '\n')
  end)
end

-- 0.6.0: the last n lines of wakes.txt, sent inside each report so Home Assistant keeps the diary
-- (no more USB mode to find out what the X4 did). About 12 short lines: well under 1 KB.
-- Sent as a list of lines, not one text with line breaks: nothing in it needs escaping, so the
-- report's JSON stays valid even if the host's encoder handles "\n" badly.
local function log_tail(n)
  local lines = {}
  for l in (read('wakes.txt') or ''):gmatch('[^\n]+') do lines[#lines + 1] = l end
  local out = {}
  for i = math.max(1, #lines - n + 1), #lines do out[#out + 1] = lines[i] end
  return out
end

-- fetch into the slot not on screen; only a whole 200 moves the pointer, so a failed fetch keeps the last good picture
local function fetch(done)
  if pending or not ctx.net then return false end
  local t0 = nil
  pcall(function() t0 = ctx.clock:millis() end)
  local slot = other_slot()
  local ok, job = pcall(function()
    -- 0.4.3: 45 s, not 20. At the cabinet half the downloads hit 20 s, and a picture half the size took
    -- as long (2026-11-28), so the time is Wi-Fi waking up, not the download.
    return ctx.net:request({ url = URL, method = 'GET', timeout_ms = 45000,
                             save = { to = 'storage', name = SLOTS[slot] } }, function(c, res)
      extend()
      pending = false
      tele.fetch_status = type(res) == 'table' and tonumber(res.status) or -1
      pcall(function() if t0 then tele.fetch_ms = ctx.clock:millis() - t0 end end)
      local got = 0
      if type(res) == 'table' and res.ok ~= false and tonumber(res.status) == 200 then
        if res.saved then
          local okz, n = pcall(function() return ctx.storage:size(SLOTS[slot]) end)
          got = (okz and tonumber(n)) or 0
        elseif type(res.body) == 'string' and #res.body > 1000 then
          -- KD-16: saved=false on a 200; write the body once (no read-back)
          if pcall(function() ctx.storage:write(SLOTS[slot], res.body) end) then got = #res.body end
        end
        if got > 1000 then pcall(function() ctx.storage:write('slot.txt', slot) end) end
      end
      tele.saved_bytes = got
      wlog('fetch ' .. (type(res) == 'table' and tostring(res.status) or 'no answer') .. ' saved=' ..
        tostring(type(res) == 'table' and res.saved) .. ' kept=' .. got .. ' slot=' .. slot)
      if done then done() end
    end)
  end)
  pending = ok and job ~= nil
  if pending then extend() end   -- ask for time up front: the wait can now be up to 45 s
  wlog(pending and 'fetch sent' or ('fetch not sent: ' .. tostring(job)))
  return pending
end

-- POST telemetry to HA; HA draws the battery into the next picture and replies {"ok": true, "next_s": N}
local function report_battery(done)
  if HOOK == '' then return false end
  -- 0.6.0: every way a report can fail now leaves a line in wakes.txt (before, a lock-screen report
  -- could vanish without a trace: seq went up on the X4, nothing reached Home Assistant)
  if not ctx.net then wlog('report not sent: no network'); return false end
  local okb, b = pcall(function() return ctx.device:battery() end)
  ha_next_s = nil
  if not okb or type(b) ~= 'table' or not tonumber(b.percent) then
    wlog('report not sent: no battery reading'); return false
  end
  local seq = (tonumber(read('seq.txt') or '') or 0) + 1
  pcall(function() ctx.storage:write('seq.txt', tostring(seq)) end)
  local t = {}
  pcall(function() t = ctx.clock:now() end)
  local body = {
    percent = math.floor(tonumber(b.percent)), charging = b.charging and true or false,
    voltage_mv = tonumber(b.voltage_mv), temperature_c = tonumber(b.temperature_c),
    reason = tele.reason, seq = seq, version = '__X4_VERSION__', next_s = tele.next_s,
    fetch_status = tele.fetch_status, fetch_ms = tele.fetch_ms, saved_bytes = tele.saved_bytes,
    device_time = string.format('%02d:%02d:%02d', t.hour or 0, t.minute or 0, t.second or 0),
    log = log_tail(12),
  }
  local okj, js = pcall(function() return ctx.json:encode(body) end)
  if not okj or type(js) ~= 'string' then
    js = string.format('{"percent":%d,"charging":%s}', math.floor(tonumber(b.percent)), b.charging and 'true' or 'false')
  end
  extend()   -- ask for time before the request, as fetch() does (the lock screen may be on a short budget)
  local ok, job = pcall(function()
    return ctx.net:request({ url = HOOK, method = 'POST', body = js, timeout_ms = 10000,
                             headers = { ['Content-Type'] = 'application/json' } }, function(c, res)
      -- 0.5.0: read HA's reply. It is tiny (about 30 bytes), so it fits the callback's time budget (KD-19).
      -- No body (unknown webhook, refused caller, HA error) or no next_s: keep the built-in schedule.
      extend()
      wlog('report ' .. (type(res) == 'table' and tostring(res.status) or 'no answer') .. ' seq=' .. seq)
      pcall(function()
        local d = ctx.json:decode(res.body)
        local n = type(d) == 'table' and tonumber(d.next_s)
        if n and n >= 30 and n <= 3600 then ha_next_s = math.floor(n) end
      end)
      if done then done() end
    end)
  end)
  local sent = ok and job ~= nil
  -- the host's error text goes to Home Assistant with the diary: blank out any URL (it carries a secret)
  wlog(sent and ('report sent seq=' .. seq) or
    ('report not sent: ' .. tostring(job):gsub('https?://%S+', '<url>'):sub(1, 80)))
  return sent
end

-- KD-13: the X4 answers only one request at a time; a second sent alongside is lost. So: picture, then battery.
local function refresh_all(done)
  local sent = fetch(function()
    -- its own step, after this callback returns (KD-19)
    local okq = pcall(function()
      ctx:after(50, function()
        if not report_battery(function() if done then done() end end) and done then done() end
      end)
    end)
    if not okq and done then done() end
  end)
  if not sent and done then done() end
  return sent
end

-- draw the current slot full screen; keep the decoded image until the next draw (freed too early it draws nothing)
local function draw(gg, note)
  if shown then pcall(function() shown:release() end); shown = nil end
  gg:clear(0)
  local b = read(SLOTS[cur_slot()])
  local okd, im = pcall(function() return b and ctx.image:decode(b) end)
  if okd and im then
    pcall(function() gg:image(im, 0, 0) end)
    shown = im
  else
    gg:text(24, 320, 'No picture yet.', { font = ctx.fonts and ctx.fonts.medium })
    gg:text(24, 360, 'Needs the home Wi-Fi.', { font = ctx.fonts and ctx.fonts.small })
  end
  if note then gg:text(16, H - 30, note, { font = ctx.fonts and ctx.fonts.small }) end
end
