-- Tunbridge Wells map: press F1 while driving to mark a map issue where you are and describe it.
--
-- F1 pauses the game, takes a screenshot and opens a small box: type what is wrong, Enter saves, Esc cancels.
-- While the box is open every game key is blocked (so F1 does not close it - use Esc or Cancel).
-- Issues go to <BeamNG user folder>/tw_issues/issues.json (+ issue_<id>.png screenshots). The review tool
-- (python review/serve.py) imports them as notes at their map position, with the screenshot.

local M = {}
local im = ui_imgui
local ffi = require('ffi')

local FILE = '/tw_issues/issues.json'
local ACTION = 'tw_reportIssue'

local state = nil            -- nil | 'shoot' (waiting for the screenshot) | 'open'
local frames = 0
local focusFrames = 0
local rec = nil
local wasPaused = false
local textPtr = im.ArrayChar(1024, '')

local MASK_OWNER = 'twIssueTyping'

local function blockInput(on)
  -- while typing, no key may drive the car, move the camera or open menus. Filtering action names is not enough:
  -- vehicle actions (ignition, clutch, gears...) live in the vehicle's own action maps, so every action map is
  -- masked for every player (the same mechanism the game uses to take driving away from a passenger).
  if on then
    local names = {}
    for k, v in pairs(core_input_actions.getActiveActions() or {}) do
      local name = type(k) == 'string' and k or (type(v) == 'table' and v.name) or nil
      if name and name ~= ACTION then table.insert(names, name) end
    end
    core_input_actionFilter.setGroup('twIssueTyping', names)
    core_input_actionFilter.addAction(0, 'twIssueTyping', true)
    for _, set in pairs(ActionMap:getList() or {}) do
      for _, am in ipairs(set) do
        if am.name and am.name:endswith('ActionMap') then
          core_input_actionFilter.setActionMapPlayerMask(MASK_OWNER, am.name, 0)
        end
      end
    end
  else
    core_input_actionFilter.addAction(0, 'twIssueTyping', false)
    core_input_actionFilter.clearActionMapPlayerMasks(MASK_OWNER)
  end
end

local function notify(title, msg)
  guihooks.trigger('toastrMsg', {type = 'info', title = title, msg = msg, config = {timeOut = 4000}})
end

local function close()
  state = nil
  local ok, err = pcall(blockInput, false)
  if not ok then log('E', 'tw_issues', 'could not restore input: ' .. tostring(err)) end
  if not wasPaused then simTimeAuthority.pause(false) end
end

local function save()
  rec.text = ffi.string(textPtr)
  local list = jsonReadFile(FILE) or {}
  table.insert(list, rec)
  jsonWriteFile(FILE, list, true)
  notify('Map issue #' .. #list .. ' saved', rec.text ~= '' and rec.text or '(no description)')
  log('I', 'tw_issues', 'saved issue ' .. rec.id .. ' at ' .. rec.x .. ', ' .. rec.y .. ': ' .. rec.text)
  close()
end

local function capture()
  local veh = be:getPlayerVehicle(0)
  local cam = core_camera.getPosition()
  local pos = veh and veh:getPosition() or cam
  local dir = veh and veh:getDirectionVector() or core_camera.getForward()
  local id = os.date('%Y%m%d_%H%M%S')
  rec = {
    id = id, time = os.date('%Y-%m-%d %H:%M:%S'), level = getCurrentLevelIdentifier and getCurrentLevelIdentifier() or '',
    x = math.floor(pos.x * 100 + 0.5) / 100, y = math.floor(pos.y * 100 + 0.5) / 100, z = math.floor(pos.z * 100 + 0.5) / 100,
    heading = math.floor((math.deg(math.atan2(dir.x, dir.y)) + 360) % 360 + 0.5),
    cam = {math.floor(cam.x * 10) / 10, math.floor(cam.y * 10) / 10, math.floor(cam.z * 10) / 10},
    speedKmh = veh and math.floor(veh:getVelocity():length() * 3.6 + 0.5) or 0,
    vehicle = veh and veh:getJBeamFilename() or '',
    screenshot = 'tw_issues/issue_' .. id,
    text = '',
  }
  -- same job the game's own screenshot key runs, written to <user>/tw_issues/issue_<id>.jpg
  local ok, err = pcall(function() screenshot.doScreenshot(nil, false, '/' .. rec.screenshot, 'jpg') end)
  if not ok then
    log('W', 'tw_issues', 'screenshot failed: ' .. tostring(err))
    rec.screenshot = nil
  end
end

local function toggle()
  if state == 'open' then close() return end
  if state then return end
  wasPaused = simTimeAuthority.getPause()
  local ok, err = pcall(capture)
  if not ok then
    log('E', 'tw_issues', 'could not mark the issue: ' .. tostring(err))
    return
  end
  simTimeAuthority.pause(true)
  ffi.fill(textPtr, 1024)
  state, frames = 'shoot', 3          -- let the screenshot happen before the box appears
end

local function onUpdate()
  if state == 'shoot' then
    frames = frames - 1
    if frames <= 0 then
      state, focusFrames = 'open', 5
      local ok, err = pcall(blockInput, true)
      if not ok then log('W', 'tw_issues', 'could not block game keys: ' .. tostring(err)) end
    end
    return
  end
  if state ~= 'open' then return end
  im.SetNextWindowPos(im.ImVec2(80, 80), im.Cond_Appearing)
  if im.Begin('Report a map issue##twIssue', nil, im.WindowFlags_AlwaysAutoResize + im.WindowFlags_NoCollapse) then
    im.Text(string.format('Marked at %.1f, %.1f  (heading %d, %d km/h)', rec.x, rec.y, rec.heading, rec.speedKmh))
    im.Text('What is wrong here? Enter saves, Esc cancels.')
    if focusFrames > 0 then
      im.SetKeyboardFocusHere()
      focusFrames = focusFrames - 1
    end
    im.PushItemWidth(560)
    if im.InputText('##twIssueText', textPtr, nil, im.InputTextFlags_EnterReturnsTrue) then
      save()
    end
    im.PopItemWidth()
    if state == 'open' then
      if im.Button('Save') then save() end
      im.SameLine()
      if im.Button('Cancel') then close() end
      if state == 'open' and im.IsKeyPressed(im.GetKeyIndex(im.Key_Escape)) then close() end
    end
  end
  im.End()
end

local function onClientEndMission()
  if state then close() end
end

-- automated check only: type `text` into the open box and save it
local function testSave(text)
  if state ~= 'open' then return false end
  ffi.copy(textPtr, text)
  save()
  return true
end

M.toggle = toggle
M.testSave = testSave
M.isOpen = function() return state == 'open' end
M.onUpdate = onUpdate
M.onClientEndMission = onClientEndMission
return M
