-- ============================================================================
-- hearthglass/obsidian.lua
--
-- Renders the Hearthglass family as Obsidian CSS themes. The palette comes
-- from hearthglass.colors, so the editor, terminal, desktop and note vault all
-- agree on every hex value.
--
-- One theme per family. Obsidian's own light/dark switch selects between the
-- two faces, so "Sea Glass" is dark on a dark base and light on a light one.
-- ============================================================================

local colors = require('hearthglass.colors')
local themes = require('hearthglass.themes')

local blend = colors.blend

local M = {}

local function rgba(hex, alpha)
  local r = tonumber(hex:sub(2, 3), 16)
  local g = tonumber(hex:sub(4, 5), 16)
  local b = tonumber(hex:sub(6, 7), 16)
  return string.format('rgba(%d, %d, %d, %s)', r, g, b, alpha)
end

local function indent(lines)
  local out = {}
  for _, line in ipairs(lines) do
    out[#out + 1] = '  ' .. line
  end
  return table.concat(out, '\n')
end

--- CSS custom properties for one face of a theme.
---@param palette table  expanded palette from hearthglass.colors
---@param kind string    'dark' | 'light'
---@return string
function M.variables(palette, kind)
  local p = palette
  local dark = kind == 'dark'

  local selection_alpha = dark and '0.22' or '0.16'
  local hover = blend(p.base0, p.base7, 0.14)
  local active = blend(p.base0, p.base7, 0.20)
  local secondary_alt = blend(p.base0, p.base7, 0.10)
  local border = blend(p.base0, p.base7, 0.30)
  local border_hover = blend(p.base0, p.base7, 0.42)
  local faint = blend(p.base3, p.base7, dark and 0.55 or 0.72)
  local guide = blend(p.base0, p.base7, 0.18)
  local selection = rgba(p.orange, selection_alpha)

  local vars = {
    { 'background-primary', p.base7 },
    { 'background-primary-alt', p.base6 },
    { 'background-secondary', p.base6 },
    { 'background-secondary-alt', secondary_alt },
    { 'background-modifier-hover', hover },
    { 'background-modifier-active', active },
    { 'background-modifier-selected', selection },
    { 'background-modifier-form-field', p.base6 },
    { 'background-modifier-border', border },
    { 'background-modifier-border-hover', border_hover },
    { 'background-modifier-border-focus', p.orange },
    { 'background-modifier-error', rgba(p.red, dark and '0.25' or '0.20') },
    { 'background-modifier-error-hover', rgba(p.red, dark and '0.35' or '0.30') },
    { 'background-modifier-success', rgba(p.green, dark and '0.25' or '0.20') },
    { 'background-modifier-message', rgba(p.base7, dark and '0.90' or '0.92') },
    { 'divider-color', border },
    { 'text-normal', p.base0 },
    { 'text-muted', p.base3 },
    { 'text-faint', faint },
    { 'text-error', p.red },
    { 'text-warning', p.warning },
    { 'text-success', p.green },
    { 'text-accent', p.orange },
    { 'text-accent-hover', p.pink },
    { 'text-selection', selection },
    { 'text-highlight-bg', rgba(p.yellow, dark and '0.28' or '0.24') },
    { 'text-on-accent', p.base7 },
    { 'text-on-accent-inverted', p.base0 },
    { 'link-color', p.blue },
    { 'link-color-hover', p.cyan },
    { 'link-external-color', p.blue },
    { 'link-external-color-hover', p.cyan },
    { 'interactive-normal', p.base6 },
    { 'interactive-hover', hover },
    { 'interactive-accent', p.orange },
    { 'interactive-accent-hover', p.pink },
    { 'interactive-success', p.green },
    { 'scrollbar-bg', 'transparent' },
    { 'scrollbar-thumb-bg', rgba(p.base3, '0.30') },
    { 'scrollbar-active-thumb-bg', p.orange },
    { 'scrollbar-width', '12px' },
    { 'code-background', p.base6 },
    { 'code-normal', p.base0 },
    { 'code-border', border },
    { 'indentation-guide-color', guide },
    { 'indentation-guide-color-active', border_hover },
    { 'tag-background', selection },
    { 'tag-color', p.orange },
    { 'hg-selection', selection },
    { 'hg-comment', p.base3 },
    { 'hg-keyword', p.rose },
    { 'hg-string', p.syntax_string },
    { 'hg-number', p.yellow },
    { 'hg-function', p.blue },
    { 'hg-type', p.syntax_type },
    { 'hg-attribute', p.pink },
    { 'hg-tag', p.orange },
    { 'hg-operator', p.base0 },
    { 'hg-property', p.base0 },
    { 'hg-variable', p.base0 },
    { 'hg-punctuation', p.base0 },
    { 'hg-boolean', p.yellow },
    { 'hg-link', p.blue },
    { 'hg-meta', p.base3 },
  }

  local pad = 0
  for _, var in ipairs(vars) do
    pad = math.max(pad, #var[1])
  end

  local lines = {}
  for _, var in ipairs(vars) do
    lines[#lines + 1] = string.format('--%s: %s;', var[1] .. string.rep(' ', pad - #var[1]), var[2])
  end
  return table.concat(lines, '\n')
end

--- Theme CSS for one family, both faces.
---@param options table
---@param key string
---@param template string
---@return string
function M.css(options, key, template)
  local theme = themes.get(key)
  local dark = colors.get_colors(key, options)
  local light = colors.get_colors(key .. '-light', options)

  local css = template
  css = css:gsub('{{NAME}}', theme.name)
  css = css:gsub('{{DARK_VARS}}', function()
    return indent(vim.split(M.variables(dark, 'dark'), '\n', { plain = true }))
  end)
  css = css:gsub('{{LIGHT_VARS}}', function()
    return indent(vim.split(M.variables(light, 'light'), '\n', { plain = true }))
  end)
  return css
end

--- manifest.json contents for one family.
---@param key string
---@return string
function M.manifest(key)
  local theme = themes.get(key)
  local json = require('hearthglass.json')
  return json.encode({
    name = theme.name,
    version = '1.0.0',
    minAppVersion = '1.0.0',
    author = 'McCune1224',
    description = 'Obsidian port of ' .. theme.name .. ' from the Hearthglass family: ' .. theme.tagline,
  }) .. '\n'
end

return M
