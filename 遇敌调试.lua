-- DeSmuME 0.9.13. Load the v3 test ROM before running this script.
-- Change enemy_id to a native monster-table ID (0 through 514).
local enemy_id = 0x01A6
local formation_hook = 0x020938CA

assert(enemy_id == math.floor(enemy_id) and enemy_id >= 0 and enemy_id < 515,
       "Invalid monster ID")
assert(memory.readword(formation_hook) == 0x8820
       and memory.readword(formation_hook + 2) == 0xD007,
       "Unexpected encounter code. Load the v3 test ROM first.")

memory.registerexec(formation_hook, 2, function()
    -- r4 points to the pending formation entry before its model is loaded.
    local entry = memory.getregister("arm9.r4")
    if not entry or entry < 0x02000000 or entry >= 0x02400000 or entry % 2 ~= 0 then
        return
    end

    local original_id = memory.readword(entry)
    if original_id >= 515 then
        return
    end

    memory.writeword(entry, enemy_id)
    memory.registerexec(formation_hook, 2, nil)
    print(string.format("Encounter replaced: %04X -> %04X", original_id, enemy_id))
end)
print(string.format("Armed for next encounter: %04X", enemy_id))
