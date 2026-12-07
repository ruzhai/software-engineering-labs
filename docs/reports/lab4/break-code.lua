-- Allow line breaks after "/" inside inline code (file paths, URLs).
function Code(el)
  if not el.text:find("/") then
    return nil
  end
  local parts = {}
  for part in (el.text .. "/"):gmatch("(.-)/") do
    parts[#parts + 1] = part
  end
  local out = {}
  for i, part in ipairs(parts) do
    local text = part .. (i < #parts and "/" or "")
    out[#out + 1] = pandoc.Code(text)
    if i < #parts then
      out[#out + 1] = pandoc.RawInline("latex", "\\allowbreak{}")
    end
  end
  return out
end
