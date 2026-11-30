-- The app: the same picture. Select: make this the lock screen. Up/Down (the Classic reports some as right/left): refresh now.
local function is_lock()
  local ok, v = pcall(function() return ctx.lockscreen and ctx.lockscreen:is_default() end)
  return ok and v == true
end
-- A hint only until the app is the lock screen; after that the picture stands alone (Noel, 2026-11-28).
local function note()
  if is_lock() then return nil end
  return 'Select = use as lock screen   Up/Down = refresh'
end
function on_load() wlog('app open, is_default=' .. tostring(is_lock())); refresh_all(redraw) end
function on_resume() refresh_all(redraw) end
function on_draw(c, gg)
  if not gg then return end
  local ok, err = pcall(draw, gg, note())
  if not ok then pcall(function() gg:text(10, 760, 'error: ' .. tostring(err):sub(1, 40)) end) end
end
function on_input(c, ev)
  if type(ev) ~= 'table' or ev.type ~= 'key' or ev.phase == 'up' then return false end
  local k = ev.key
  wlog('key ' .. tostring(k))   -- learn the Classic's real key names
  if k == 'ok' or k == 'enter' or k == 'select' or k == 'confirm' or k == 'center' then
    -- always (re)claim the lock screen: an update can drop it while is_default() still says true
    local ok, r = pcall(function() return ctx.lockscreen:set_default() end)
    wlog('OK pressed: set_default ' .. tostring(ok) .. ' ' .. tostring(r) .. ' is_default=' .. tostring(is_lock()))
    redraw(); return true
  elseif k == 'right' or k == 'left' or k == 'up' or k == 'down' or k == 'next' or k == 'prev' then
    tele.reason = 'button'; refresh_all(redraw); return true
  end
  return false
end
