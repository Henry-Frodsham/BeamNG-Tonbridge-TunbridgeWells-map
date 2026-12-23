-- Top-down orthographic captures of the current level for QA (Tunbridge Wells map generator).
-- Jobs: /tw_capture/jobs.json = {"height":120, "settle":4, "first_settle":20, "quit":true, "hq":true,
--                                 "jobs":[{"name":"x","x":0,"y":0,"size":120}, ...]}
-- A job with "eye":[x,y,h], "at":[x,y,h] (and "fov") is a view from the ground instead.
-- Output: screenshots/tw_capture/<name>.png  (+ /tw_capture/done.txt when finished)
local M = {}
local cfg, idx, state, t = nil, 0, 'wait_level', 0
local logTag = 'tw_capture'
local ortho = {size = 120, nearClip = 0.5, farClip = 3000}
local savedSettings = nil
local HQ = {GraphicTextureQuality = 'High', GraphicTerrainQuality = 'High', GraphicMeshQuality = 'High'}

local function groundZ(x, y)
  local z = core_terrain and core_terrain.getTerrainHeight and core_terrain.getTerrainHeight(vec3(x, y, 0))
  return z or 0
end

local function fx(name, on)
  local o = scenetree.findObject(name)
  if o then if on then o:enable() else o:disable() end end
end

local function prepScene()
  pcall(function() core_environment.setTimeOfDay({time = 0.0, play = false}) end)   -- 0 = midday
  pcall(function() local v = be:getPlayerVehicle(0); if v then v:setActive(0) end end)
  pcall(function() if ui_visibility then ui_visibility.set(false) end end)
  fx('PostFxMotionBlur', false); fx('DOFPostEffect', false)                      -- runtime only, not saved
  if cfg.hq then
    pcall(function()
      local s = extensions.core_settings_settings
      savedSettings = {}
      for k, v in pairs(HQ) do savedSettings[k] = s.getValue(k) end
      s.setState(HQ)
      log('I', logTag, 'quality raised for capture: ' .. dumps(savedSettings))
    end)
  end
  extensions.load('core_orthoCamera')
  if cfg.pre_lua then
    local f, e = loadstring(cfg.pre_lua)
    if f then local ok, r = pcall(f); log('I', logTag, 'pre_lua: ' .. tostring(ok) .. ' ' .. tostring(r)) else log('E', logTag, 'pre_lua: ' .. tostring(e)) end
  end
end

local function restore()
  if savedSettings then
    pcall(function() extensions.core_settings_settings.setState(savedSettings) end)
    log('I', logTag, 'settings restored')
  end
  pcall(function() core_orthoCamera.enable(false) end)
end

local function persp()
  local j = cfg.jobs[idx]
  return (cfg.mode or 'ortho') == 'persp' or (j and j.eye ~= nil)
end

local function place(j)
  if j.eye then   -- view from the ground: eye / at = {x, y, metres above the terrain}, e.g. a driver looking at a sign
    core_orthoCamera.enable(false)
    local e = vec3(j.eye[1], j.eye[2], groundZ(j.eye[1], j.eye[2]) + j.eye[3])
    local a = vec3(j.at[1], j.at[2], groundZ(j.at[1], j.at[2]) + j.at[3])
    core_camera.setByName(0, 'free')
    core_camera.globalCameraFunction('free', 'setPosition', e)
    core_camera.globalCameraFunction('free', 'setRotation', quatFromDir((a - e):normalized(), vec3(0, 0, 1)))
    core_camera.globalCameraFunction('free', 'setFOV', j.fov or 50)
    return
  end
  ortho.size = j.size or 120
  local z
  if persp() then
    -- narrow perspective from high up: vertical extent = size at ground level
    local fov = cfg.fov or 12
    z = groundZ(j.x, j.y) + (ortho.size / 2) / math.tan(math.rad(fov / 2))
    core_orthoCamera.enable(false)
  else
    z = groundZ(j.x, j.y) + (cfg.height or 120)
  end
  core_camera.setByName(0, 'free')
  core_camera.globalCameraFunction('free', 'setPosition', vec3(j.x, j.y, z))
  core_camera.globalCameraFunction('free', 'setRotation', quatFromDir(vec3(0, 0, -1), vec3(0, 1, 0)))
  if persp() then
    core_camera.globalCameraFunction('free', 'setFOV', cfg.fov or 12)
  else
    core_orthoCamera.enable(true, ortho)
  end
end

function M.onUpdate(dtReal)
  if state == 'done' then return end
  t = t + (dtReal or 0)
  if state == 'wait_level' then
    if getCurrentLevelIdentifier and getCurrentLevelIdentifier() and core_camera and t > 5 then
      cfg = jsonReadFile('/tw_capture/jobs.json')
      if not cfg or not cfg.jobs then log('E', logTag, 'no /tw_capture/jobs.json'); state = 'done'; return end
      log('I', logTag, 'level ready, ' .. #cfg.jobs .. ' jobs')
      prepScene()
      idx, state, t = 0, 'next', 0
    end
    return
  end
  if state ~= 'next' and not persp() then core_orthoCamera.setOptions(ortho) end                 -- ortho must be refreshed each frame
  if state == 'next' then
    idx = idx + 1
    if idx > #cfg.jobs then
      log('I', logTag, 'all captures done')
      restore()
      writeFile('/tw_capture/done.txt', tostring(#cfg.jobs))
      state = 'done'
      if cfg.quit and shutdown then shutdown(0) end
      return
    end
    local jl = cfg.jobs[idx].lua
    if jl then local f = loadstring(jl); if f then pcall(f) end end
    place(cfg.jobs[idx])
    state, t = 'settle', 0
  elseif state == 'settle' then
    local need = (idx == 1) and (cfg.first_settle or 20) or (cfg.settle or 4)
    if t > need then
      local j = cfg.jobs[idx]
      require('screenshot').createScreenshotTracked({filename = 'screenshots/tw_capture/' .. j.name, writeJPG = false, superSampling = 1})
      log('I', logTag, string.format('shot %d/%d %s', idx, #cfg.jobs, j.name))
      state, t = 'shot', 0
    end
  elseif state == 'shot' then
    -- the picture is written some frames later: moving on early gave every job the last job's view (0.41)
    if (t > 1.5 and FS:fileExists('/screenshots/tw_capture/' .. cfg.jobs[idx].name .. '.png')) or t > 45 then state = 'next' end
  end
end

function M.onExtensionUnloaded() restore() end

return M
