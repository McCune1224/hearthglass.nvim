-- ============================================================================
-- obsidian/build.lua
--
-- Generates the Obsidian themes from the Hearthglass palette.
--
-- Run it with Neovim, from the root of the repository:
--
--   nvim --headless -l obsidian/build.lua                     # write obsidian/<key>/
--   nvim --headless -l obsidian/build.lua --theme seaglass    # one family
--   nvim --headless -l obsidian/build.lua --install DIR       # also copy into a vault
--
-- DIR is the vault's themes directory, e.g. "~/Notes/.obsidian/themes".
-- Without a value, --install uses $HOME/.obsidian/themes.
--
-- The same two options as the colorscheme are honored:
--
--   --low-blue-light        light face only: lift the paper toward white
--   --colorblind MODE       deutan | protan | tritan | true
--
-- Every value comes from lua/hearthglass/themes.lua through
-- hearthglass.colors, so the vault cannot drift from the editor family.
-- ============================================================================

local script = debug.getinfo(1, 'S').source:sub(2)
local root = vim.fn.fnamemodify(script, ':p:h:h')

vim.opt.runtimepath:prepend(root)
package.path = root .. '/lua/?.lua;' .. root .. '/lua/?/init.lua;' .. package.path

local themes = require('hearthglass.themes')
local obsidian = require('hearthglass.obsidian')

local options = { low_blue_light = false, colorblind = false }
local install_dir = nil
local only = nil

local args = _G.arg or {}
local i = 1
while i <= #args do
  local arg = args[i]
  if arg == '--low-blue-light' then
    options.low_blue_light = true
  elseif arg == '--colorblind' then
    options.colorblind = true
    if args[i + 1] and not args[i + 1]:match('^%-') then
      options.colorblind = args[i + 1]
      i = i + 1
    end
  elseif arg == '--theme' then
    only = args[i + 1]
    i = i + 1
  elseif arg == '--install' then
    install_dir = args[i + 1]
    if install_dir and install_dir:match('^%-') then
      install_dir = nil
    else
      i = i + 1
    end
    install_dir = install_dir or (os.getenv('HOME') .. '/.obsidian/themes')
  end
  i = i + 1
end

if only and not themes.themes[only] then
  error(('unknown theme: %s'):format(only))
end

local template = assert(io.open(root .. '/obsidian/template.css')):read('*a')

local function write(file, contents)
  vim.fn.mkdir(vim.fn.fnamemodify(file, ':h'), 'p')
  local handle = assert(io.open(file, 'w'))
  handle:write(contents)
  handle:close()
end

local function build(key, dir)
  local theme = themes.get(key)
  write(dir .. '/theme.css', obsidian.css(options, key, template))
  write(dir .. '/manifest.json', obsidian.manifest(key))
  print('wrote ' .. dir .. '/ (' .. theme.name .. ')')
end

local keys = only and { only } or themes.order

for _, key in ipairs(keys) do
  local theme = themes.get(key)
  local dir = root .. '/obsidian/' .. key
  build(key, dir)
  if install_dir then
    -- Obsidian shows the folder name in the picker, so install under the
    -- display name ("Sea Glass") rather than the colorscheme key.
    build(key, vim.fn.expand(install_dir) .. '/' .. theme.name)
  end
end
