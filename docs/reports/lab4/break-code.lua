-- Permit line breaks at path and identifier separators in inline code.
function Code(el)
  if not el.text:find("[/_.]") then
    return nil
  end
  local out = {}
  local start = 1
  while true do
    local position = el.text:find("[/_.]", start)
    if not position then break end
    out[#out + 1] = pandoc.Code(el.text:sub(start, position))
    out[#out + 1] = pandoc.RawInline("latex", "\\allowbreak{}")
    start = position + 1
  end
  if start <= #el.text then
    out[#out + 1] = pandoc.Code(el.text:sub(start))
  end
  return out
end
